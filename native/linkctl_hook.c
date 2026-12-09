/*
 * linkctl hook: writes region frames into the flight application's own
 * outgoing link stream by interposing on one SDK export.
 *
 * Loaded by the injected Java module (System.loadLibrary).  A constructor
 * spawns an installer thread that waits for the SDK library, copies its
 * first 16 bytes into a trampoline, and patches them to jump here.  Every
 * call is forwarded unchanged; when armed, framed records are emitted
 * through the original function first, using the same `this` and second
 * argument the call arrived with.
 */
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <dlfcn.h>
#include <pthread.h>
#include <time.h>
#include <unistd.h>
#include <jni.h>
#include <sys/mman.h>
#include <stdatomic.h>

static pthread_mutex_t hook_mutex = PTHREAD_RECURSIVE_MUTEX_INITIALIZER_NP;

typedef long (*send_fn)(void *, void *, const unsigned char *, size_t);

static uint8_t crc8_table[256];
static uint16_t crc16_table[256];

static volatile uint8_t installed;
static send_fn trampoline_fn;
static void *cached_self;
static struct timespec last_intercept_ts;

static uint8_t env_byte2, env_byte3;
static uint8_t captured[512];
static uint32_t captured_len;
static char sn_buf[24];
static uint32_t sn_len;

struct record {
    uint8_t receiver;
    uint8_t cmd_set;
    uint8_t cmd_id;
    uint8_t payload[16];
    uint32_t payload_len;
};

/* Worldwide profile (FCC): "AU" payload, arm/guard/region/region/arm. */
static const struct record fcc_records[5] = {
    {0x12, 0x10, 0x58, {0x03, 0x01, 0x00}, 3},
    {0x1F, 0x00, 0x00, {0x00, 0x00, 0x01}, 3},
    {0x09, 0x07, 0x30, {0x41, 0x55, 0x00, 0x00, 0x41, 0x55, 0x00, 0x00, 0x01, 0x00}, 10},
    {0x09, 0x07, 0x30, {0x41, 0x55, 0x00, 0x00, 0x41, 0x55, 0x00, 0x00, 0x01, 0x00}, 10},
    {0x12, 0x10, 0x58, {0x03, 0x01, 0x00}, 3},
};

/* European profile (CE): "DE" payload. */
static const struct record ce_records[5] = {
    {0x12, 0x10, 0x58, {0x03, 0x01, 0x00}, 3},
    {0x1F, 0x00, 0x00, {0x00, 0x00, 0x01}, 3},
    {0x09, 0x07, 0x30, {0x44, 0x45, 0x00, 0x00, 0x44, 0x45, 0x00, 0x00, 0x01, 0x00}, 10},
    {0x09, 0x07, 0x30, {0x44, 0x45, 0x00, 0x00, 0x44, 0x45, 0x00, 0x00, 0x01, 0x00}, 10},
    {0x12, 0x10, 0x58, {0x03, 0x01, 0x00}, 3},
};

static const struct record *active_table;
static uint32_t active_rounds = 5;
static uint8_t override_receiver;
static _Atomic uint16_t sequence_counter = 0x1001;

static uint16_t next_seq(void) {
    return atomic_fetch_add(&sequence_counter, 1);
}

static volatile uint32_t armed;
static uint8_t phase;
static uint32_t round_index;
static uint32_t burst_index;
static uint32_t phase1_sent;
static struct timespec last_inject_ts;

static volatile uint32_t led_armed;
static uint8_t led_value;
static uint32_t led_sent;
static struct timespec last_led_ts;

static long long ms_since(const struct timespec *then, const struct timespec *now) {
    long long a = (long long)now->tv_sec * 1000 + now->tv_nsec / 1000000;
    long long b = (long long)then->tv_sec * 1000 + then->tv_nsec / 1000000;
    return a - b;
}

static uint8_t crc8_of(const uint8_t *data, size_t len) {
    /* Covers DUML bytes 1..2: callers pass [len, ver] with seed folded. */
    uint8_t crc = crc8_table[0x22];
    for (size_t i = 0; i < len; i++) {
        crc = crc8_table[(crc ^ data[i]) & 0xFF];
    }
    return crc;
}

static uint16_t crc16_of(const uint8_t *data, size_t len) {
    uint16_t crc = 0x3692;
    for (size_t i = 0; i < len; i++) {
        crc = (uint16_t)((crc >> 8) ^ crc16_table[(crc ^ data[i]) & 0xFF]);
    }
    return crc;
}

/* Builds one DUML frame (without envelope) into `out`, returns its length. */
static size_t build_frame(uint8_t *out, const struct record *rec) {
    size_t total = rec->payload_len + 13;
    out[0] = 0x55;
    out[1] = (uint8_t)(total & 0xFF);
    out[2] = (uint8_t)(0x04 | ((total >> 8) & 0x03));
    const uint8_t tail[2] = {out[1], out[2]};
    out[3] = crc8_of(tail, 2);
    out[4] = 0x02;
    out[5] = rec->receiver;
    uint16_t seq = next_seq();
    out[6] = (uint8_t)(seq & 0xFF);
    out[7] = (uint8_t)((seq >> 8) & 0xFF);
    out[8] = 0x20;
    out[9] = rec->cmd_set;
    out[10] = rec->cmd_id;
    memcpy(out + 11, rec->payload, rec->payload_len);
    uint16_t crc = crc16_of(out, total - 2);
    out[total - 2] = (uint8_t)(crc & 0xFF);
    out[total - 1] = (uint8_t)((crc >> 8) & 0xFF);
    return total;
}

/* Wraps a DUML frame in the 8-byte link envelope and sends it via the
 * host's own write function. */
static void send_wrapped(void *self, void *arg1, const uint8_t *frame, size_t frame_len) {
    uint8_t packet[8 + 1024];
    if (frame_len + 8 > sizeof(packet)) {
        return;
    }
    packet[0] = 0x55;
    packet[1] = 0xCC;
    packet[2] = env_byte2;
    packet[3] = env_byte3;
    packet[4] = (uint8_t)(frame_len & 0xFF);
    packet[5] = (uint8_t)((frame_len >> 8) & 0xFF);
    packet[6] = 0x00;
    packet[7] = 0x00;
    memcpy(packet + 8, frame, frame_len);
    trampoline_fn(self, arg1, packet, frame_len + 8);
}

static void send_record(void *self, void *arg1, const struct record *rec) {
    uint8_t frame[1024];
    size_t len = build_frame(frame, rec);
    send_wrapped(self, arg1, frame, len);
}

static void send_led(void *self, void *arg1) {
    uint8_t frame[18];
    frame[0] = 0x55;
    frame[1] = 0x12;
    frame[2] = 0x04;
    const uint8_t tail[2] = {frame[1], frame[2]};
    frame[3] = crc8_of(tail, 2);
    frame[4] = 0x02;
    frame[5] = 0x03;
    uint16_t seq = next_seq();
    frame[6] = (uint8_t)(seq & 0xFF);
    frame[7] = (uint8_t)((seq >> 8) & 0xFF);
    frame[8] = 0x40;
    frame[9] = 0x03;
    frame[10] = 0xF9;
    frame[11] = 0xA2;
    frame[12] = 0x59;
    frame[13] = 0xCE;
    frame[14] = 0xED;
    frame[15] = led_value;
    uint16_t crc = crc16_of(frame, 16);
    frame[16] = (uint8_t)(crc & 0xFF);
    frame[17] = (uint8_t)((crc >> 8) & 0xFF);
    send_wrapped(self, arg1, frame, sizeof(frame));
}

static int sn_charset_ok(const uint8_t *p, size_t n) {
    if (n < 10 || n > 24) {
        return 0;
    }
    for (size_t i = 0; i < n; i++) {
        uint8_t c = p[i];
        if (!((c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z'))) {
            return 0;
        }
    }
    return 1;
}
static long hooked(void *self, void *arg1, const unsigned char *buf, size_t len) {
    pthread_mutex_lock(&hook_mutex);
    cached_self = self;
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    last_intercept_ts = now;

    if (buf && len >= 8 && buf[0] == 0x55 && buf[1] == 0xCC) {
        env_byte2 = buf[2];
        env_byte3 = buf[3];
    }
    if (buf && len >= 0x15 && buf[8] == 0x55 && buf[0x11] == 0x51 && buf[0x12] == 0x1A) {
        if (len <= sizeof(captured)) {
            memcpy(captured, buf, len);
            captured_len = (uint32_t)len;
        }
        if (sn_len == 0 && len >= 0x1A) {
            size_t k = len - 0x18;
            if (k > 24) k = 24;
            if (sn_charset_ok(buf + 0x16, k)) {
                memcpy(sn_buf, buf + 0x16, k);
                sn_len = (uint32_t)k;
            }
        }
    }

    if (armed && active_table) {
        if ((phase & 1) == 0) {
            long long wait = (burst_index > 0 && round_index == 0) ? 200 : 30;
            if (ms_since(&last_inject_ts, &now) >= wait) {
                send_record(self, arg1, &active_table[round_index]);
                clock_gettime(CLOCK_MONOTONIC, &last_inject_ts);
                round_index++;
                if (round_index >= active_rounds) {
                    round_index = 0;
                    burst_index++;
                    if (burst_index >= 2) {
                        if (captured_len > 0x0D || sn_len >= 0x0A) {
                            phase = 1;
                            phase1_sent = 0;
                            last_inject_ts.tv_sec -= 3;
                        } else {
                            armed = 0;
                        }
                    }
                }
            }
        } else {
            long long wait = (phase1_sent == 0) ? 2000 : 0;
            if (ms_since(&last_inject_ts, &now) >= wait) {
                if (captured_len >= 0x0E) {
                    uint8_t copy[512];
                    size_t n = captured_len;
                    if (n > sizeof(copy)) n = sizeof(copy);
                    memcpy(copy, captured, n);
                    /* DUML receiver sits at envelope(8) + 5. */
                    copy[8 + 5] = override_receiver;
                    /* Fresh sequence at envelope(8) + 6..7. */
                    uint16_t seq = next_seq();
                    copy[8 + 6] = (uint8_t)(seq & 0xFF);
                    copy[8 + 7] = (uint8_t)((seq >> 8) & 0xFF);
                    size_t total = n - 8;
                    uint16_t crc = crc16_of(copy + 8, total - 2);
                    copy[8 + total - 2] = (uint8_t)(crc & 0xFF);
                    copy[8 + total - 1] = (uint8_t)((crc >> 8) & 0xFF);
                    if (trampoline_fn) {
                        trampoline_fn(self, arg1, copy, n);
                    }
                } else if (sn_len >= 10) {
                    struct record rec;
                    memset(&rec, 0, sizeof(rec));
                    rec.receiver = override_receiver;
                    rec.cmd_set = 0x51;
                    rec.cmd_id = 0x1A;
                    rec.payload[0] = 0x00;
                    rec.payload[1] = 0x00;
                    rec.payload[2] = override_receiver;
                    memcpy(rec.payload + 3, sn_buf, sn_len);
                    rec.payload_len = 3 + sn_len;
                    send_record(self, arg1, &rec);
                }
                phase1_sent++;
                clock_gettime(CLOCK_MONOTONIC, &last_inject_ts);
            }
        }
    }

    if (led_armed && ms_since(&last_led_ts, &now) >= 120) {
        send_led(self, arg1);
        clock_gettime(CLOCK_MONOTONIC, &last_led_ts);
        if (++led_sent >= 10) {
            led_armed = 0;
        }
    }

    pthread_mutex_unlock(&hook_mutex);
    if (trampoline_fn) {
        return trampoline_fn(self, arg1, buf, len);
    }
    return 0;
}


/* Writes a 16-byte absolute jump: `ldr x16,#8 ; br x16 ; .quad addr`
 * on AArch64, `movabs rax, addr ; jmp rax ; nop*4` on x86-64 (host tests). */
static void write_jump(void *dst, const void *addr) {
#if defined(__aarch64__)
    uint32_t stub[2] = {0x58000050u, 0xD61F0200u};
    memcpy(dst, stub, sizeof(stub));
    memcpy((char *)dst + 8, &addr, 8);
#elif defined(__x86_64__)
    uint8_t bytes[16];
    bytes[0] = 0x48;
    bytes[1] = 0xB8;
    memcpy(bytes + 2, &addr, 8);
    bytes[10] = 0xFF;
    bytes[11] = 0xE0;
    bytes[12] = bytes[13] = bytes[14] = bytes[15] = 0x90;
    memcpy(dst, bytes, sizeof(bytes));
#else
    (void)dst;
    (void)addr;
#endif
}

static void *installer(void *unused) {
    (void)unused;
    static const char lib_name[] = "libsdk_jni.so";
    static const char symbol_name[] =
        "_ZN3uav4core14AoaServicePort4Impl8SendDataERKNSt6__ndk112basic_stringIcNS3_11char_traitsIcEENS3_9allocatorIcEEEEPhm";
    void *handle = NULL;
    void *fn = NULL;
    for (int attempt = 0; attempt < 600 && !fn; attempt++) {
        handle = dlopen(lib_name, RTLD_NOW | RTLD_NOLOAD);
        if (handle) {
            fn = dlsym(handle, symbol_name);
        }
        if (!fn) {
            usleep(500000);
        }
    }
    if (!fn) {
        return NULL;
    }
    long page = sysconf(_SC_PAGESIZE);
    if (page <= 0) {
        page = 4096;
    }
    void *tramp = mmap(NULL, 64, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (tramp == MAP_FAILED) {
        return NULL;
    }
#if defined(__aarch64__)
    {
        uint32_t insn[4];
        memcpy(insn, fn, sizeof(insn));
        for (int i = 0; i < 4; i++) {
            uint32_t w = insn[i];
            int pc_rel = ((w >> 26) == 0x05 || (w >> 26) == 0x25 ||
                          (w & 0x9F000000u) == 0x90000000u || (w & 0x9F000000u) == 0x10000000u ||
                          (w & 0x7E000000u) == 0x34000000u || (w & 0x7E000000u) == 0x36000000u ||
                          (w & 0xFF000010u) == 0x54000000u);
            if (pc_rel) {
                return NULL; /* not safely relocatable; leave the SDK untouched */
            }
        }
    }
#endif
    memcpy(tramp, fn, 16);
    write_jump((char *)tramp + 16, (char *)fn + 16);
    __builtin___clear_cache(tramp, (char *)tramp + 64);
    if (mprotect(tramp, 64, PROT_READ | PROT_EXEC) != 0) {
        return NULL;
    }
    trampoline_fn = (send_fn)tramp;

    uintptr_t lo = (uintptr_t)fn & ~((uintptr_t)page - 1);
    uintptr_t hi = ((uintptr_t)fn + page + 15) & ~((uintptr_t)page - 1);
    if (mprotect((void *)lo, hi - lo, PROT_READ | PROT_WRITE | PROT_EXEC) != 0 &&
        mprotect((void *)lo, hi - lo, PROT_READ | PROT_WRITE) != 0) {
        return NULL;
    }
    write_jump(fn, (void *)hooked);
    __builtin___clear_cache(fn, (char *)fn + 16);
    mprotect((void *)lo, hi - lo, PROT_READ | PROT_EXEC);
    installed = 1;
    return NULL;
}

__attribute__((constructor)) static void init_hook(void) {
    for (int i = 0; i < 256; i++) {
        uint8_t c = (uint8_t)i;
        for (int bit = 0; bit < 8; bit++) {
            c = (c & 1) ? (uint8_t)((c >> 1) ^ 0x8C) : (uint8_t)(c >> 1);
        }
        crc8_table[i] = c;
        uint16_t d = (uint16_t)i;
        for (int bit = 0; bit < 8; bit++) {
            d = (d & 1) ? (uint16_t)((d >> 1) ^ 0x8408) : (uint16_t)(d >> 1);
        }
        crc16_table[i] = d;
    }
    pthread_t thread;
    if (pthread_create(&thread, NULL, installer, NULL) == 0) {
        pthread_detach(thread);
    }
}


/* JNI surface used by the Java module. */

static int arm_region(const struct record *table) {
    pthread_mutex_lock(&hook_mutex);
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    if (!installed || !cached_self) {
        return -1;
    }
    if (ms_since(&last_intercept_ts, &now) > 2999) {
        return -10;
    }
    active_table = table;
    active_rounds = 5;
    override_receiver = 0;
    atomic_store(&sequence_counter, 0x1001);
    phase = 0;
    round_index = 0;
    burst_index = 0;
    phase1_sent = 0;
    clock_gettime(CLOCK_MONOTONIC, &last_inject_ts);
    last_inject_ts.tv_sec -= 3;
    armed = 1;
    pthread_mutex_unlock(&hook_mutex);
    return 0;
}

JNIEXPORT jint JNICALL
Java_dev_rcn3_linkctl_HookGlue_nativeReady(JNIEnv *env, jobject thiz) {
    (void)env; (void)thiz;
    return (installed && cached_self) ? 1 : 0;
}

JNIEXPORT jint JNICALL
Java_dev_rcn3_linkctl_HookGlue_nativeApplyRegion(JNIEnv *env, jobject thiz, jboolean worldwide) {
    (void)env; (void)thiz;
    return arm_region(worldwide ? fcc_records : ce_records);
}

JNIEXPORT jint JNICALL
Java_dev_rcn3_linkctl_HookGlue_nativeLed(JNIEnv *env, jobject thiz, jboolean on) {
    (void)env; (void)thiz;
    pthread_mutex_lock(&hook_mutex);
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    if (!installed || !cached_self) {
        pthread_mutex_unlock(&hook_mutex);
        return -1;
    }
    if (ms_since(&last_intercept_ts, &now) > 2999) {
        pthread_mutex_unlock(&hook_mutex);
        return -10;
    }
    led_value = on ? 0xEF : 0x00;
    led_sent = 0;
    clock_gettime(CLOCK_MONOTONIC, &last_led_ts);
    last_led_ts.tv_sec -= 3;
    led_armed = 1;
    pthread_mutex_unlock(&hook_mutex);
    return 0;
}

