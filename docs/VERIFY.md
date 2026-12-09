# Verification

Everything below runs offline and needs no vendor APK:

```sh
./scripts/verify.sh
```

It performs five checks and fails on the first mismatch.

## 1. Payload build

`payload/build.sh` compiles `payload/src` with `javac --release 8` against
`android.jar` and converts the classes with `d8 --min-api 24`.

## 2. Payload class set

`dexdump -f prebuilt/payload.dex` must list exactly the module classes
(`dev.rcn3.linkctl.*`).  The script fails if a class outside that package
appears, which is what keeps vendor code out of the repository.

## 3. Frame vectors

`payload/tests/.../FrameTest.java` rebuilds the region bursts with a fixed
sequence and compares them byte for byte against vectors produced by an
independent implementation of the wire format:

| frame | expected hex |
| --- | --- |
| arm | `5510045682120010201058030100748d` |
| guard | `55100456821f0110200000000001a262` |
| region (worldwide) | `5517043882090210200730415500004155000001009704` |
| region (Europe) | `5517043882090210200730444500004445000001007fc7` |

The same test checks the 512-byte USB record envelope (magic, route,
length, padding) and both CRC implementations.

## 4. Manifest rewrite

`patcher/tests/test_axml.py` builds a synthetic APK with `aapt2`, then:

* parses and re-emits its binary manifest — the `aapt2 dump xmltree` output
  must be unchanged;
* injects the provider and activity — the xmltree diff must contain only
  those two elements, with `exported=false` on the provider.

## 5. End-to-end patch of a fixture

The suite patches a small `aapt2`-built APK with the real patcher, signs it
with a throwaway key, verifies the signature with `apksigner`, and checks
that the resulting manifest declares both components and that a payload dex
was appended with an intact archive.

## 6. Real APK, member-level diff

After patching a real APK, `scripts/compare-apks.py stock.apk patched.apk`
re-reads both archives and fails unless the only differences are
`AndroidManifest.xml`, the added payload dex and the signature files, with
every other member byte-identical (compressed stream included).

Observed on DJI Fly 1.21.18 (17,126 members):

```
removed   : META-INF/DJI.RSA, META-INF/DJI.SF
added     : META-INF/LINKCTL.RSA, META-INF/LINKCTL.SF, classes2.dex
changed   : AndroidManifest.xml, META-INF/MANIFEST.MF
raw diffs : AndroidManifest.xml, META-INF/MANIFEST.MF
zip test  : None
```

## 7. Android runtime

The module was installed on an Android 14 x86_64 emulator with a host app
that listens on `127.0.0.1:40009`.  Start-up produced exactly ten frames
(two rounds of arm, guard, region, region, arm), every CRC valid, and a
`dev.rcn3.linkctl.CONTROL` broadcast switched the payload to the European
profile.

## Native hook (host-side proof)

`native/linkctl_hook.c` was exercised on the host against a fake SDK
library exporting the same send function name.  The installer patched it,
learned the 512-byte record route from live traffic, and emitted exactly
ten frames (two rounds of arm, guard, region, region, arm) through the
original function while forwarding host traffic unchanged.  Every injected
frame passed CRC8/CRC16 validation independently in Python.

## What is *not* verified offline

The radio link itself.  Frames are verified byte for byte, and the module
is exercised on an Android runtime with a loopback listener, but confirming
that a specific controller accepts the region write requires the
controller.  If a burst has no effect on your hardware, restore the stock
application.

## ARM64 VM (translated) proof

The patched APK was installed on an Android 14 emulator with native
translation and the hook library was verified *extracted by the system*
(`lib/arm64/liblinkctl_hook.so` present, mode 0755).  A host-side harness
implementing the SDK send function at the real path proved the hook on a
live Android aarch64 process: it learned the record route, injected the
ten-frame burst through the original function, and forwarded host traffic
byte for byte.  Stock DJI Fly itself cannot start under translation
(AppGuard's native entry points are not found there), which is an
environment limit, not a patch defect; on a real ARM device the libraries
load natively.
