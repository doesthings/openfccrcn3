package dev.rcn3.linkctl;

/**
 * DUML frame builder.
 *
 * Wire layout (little endian, 13-byte overhead):
 *   0     0x55
 *   1     total length low byte
 *   2     (version &lt;&lt; 2) | (length &gt;&gt; 8)
 *   3     CRC-8 over bytes 0..2
 *   4     sender
 *   5     receiver
 *   6..7  sequence
 *   8     flags
 *   9     command set
 *   10    command id
 *   11..  payload
 *   last 2  CRC-16 over everything before it
 */
public final class Duml {

    public static final int MAX_FRAME = 0x3FF;

    private static final int[] CRC8_TABLE = new int[256];
    private static final int[] CRC16_TABLE = new int[256];

    static {
        for (int i = 0; i < 256; i++) {
            int c8 = i;
            int c16 = i;
            for (int bit = 0; bit < 8; bit++) {
                c8 = (c8 & 1) != 0 ? (c8 >>> 1) ^ 0x8C : c8 >>> 1;
                c16 = (c16 & 1) != 0 ? (c16 >>> 1) ^ 0x8408 : c16 >>> 1;
            }
            CRC8_TABLE[i] = c8 & 0xFF;
            CRC16_TABLE[i] = c16 & 0xFFFF;
        }
    }

    private Duml() {
    }

    public static int crc8(byte[] data, int length) {
        int crc = 0x77;
        for (int i = 0; i < length; i++) {
            crc = CRC8_TABLE[(crc ^ data[i]) & 0xFF];
        }
        return crc & 0xFF;
    }

    public static int crc16(byte[] data, int length) {
        int crc = 0x3692;
        for (int i = 0; i < length; i++) {
            crc = ((crc >>> 8) ^ CRC16_TABLE[(crc ^ data[i]) & 0xFF]) & 0xFFFF;
        }
        return crc;
    }

    public static byte[] frame(int sender, int receiver, int cmdSet, int cmdId,
                               byte[] payload, int flags, int sequence, int version) {
        int length = payload.length + 13;
        if (length > MAX_FRAME) {
            throw new IllegalArgumentException("frame too long: " + length);
        }
        byte[] out = new byte[length];
        out[0] = 0x55;
        out[1] = (byte) (length & 0xFF);
        out[2] = (byte) (((version & 0x3F) << 2) | ((length >> 8) & 0x03));
        out[3] = (byte) crc8(out, 3);
        out[4] = (byte) sender;
        out[5] = (byte) receiver;
        out[6] = (byte) (sequence & 0xFF);
        out[7] = (byte) ((sequence >> 8) & 0xFF);
        out[8] = (byte) flags;
        out[9] = (byte) cmdSet;
        out[10] = (byte) cmdId;
        System.arraycopy(payload, 0, out, 11, payload.length);
        int crc = crc16(out, length - 2);
        out[length - 2] = (byte) (crc & 0xFF);
        out[length - 1] = (byte) ((crc >> 8) & 0xFF);
        return out;
    }
}
