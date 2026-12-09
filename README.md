# RC-N3 Link Control Patcher

[![CI](https://github.com/doesthings/openfccrcn3/actions/workflows/ci.yml/badge.svg)](https://github.com/doesthings/openfccrcn3/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/doesthings/openfccrcn3)](https://github.com/doesthings/openfccrcn3/releases/latest)

Adds a link-region control module to a copy of the DJI Fly app **you already
own**. This repository ships no vendor code — only the patcher, the injected
module built from the sources here, and complete offline verification. The
patched app can switch an RC-N3 controller link between the worldwide
(FCC) and European (CE) profiles, applies worldwide at startup, keeps it
applied while flying, and exposes a floating FCC/CE toggle plus a control
screen. No servers, no accounts, no licence checks, no serial numbers.

> Companion app: [doesthings/rcn3-linkctl](https://github.com/doesthings/rcn3-linkctl)
> — the same region control as a standalone front-end when you don't want to
> patch the flight app.

## Quick start

**Requirements:** Python 3.9+, a JDK (`keytool`, `apksigner`), Android SDK
build-tools (`zipalign`, `apksigner`, `d8`) via `ANDROID_HOME` (or
`%LOCALAPPDATA%\Android\Sdk` on Windows), and the official DJI Fly APK
obtained by you.

Linux / macOS:

```sh
./payload/build.sh
./native/build.sh
cd patcher
python3 -m patchtool.cli /path/to/DJIFly.apk --out DJIFly-linkctl.apk --local
```

Windows (PowerShell or cmd):

```powershell
.\patch.ps1 -Apk C:\path\to\DJIFly.apk -Out DJIFly-linkctl.apk -Local
```

```bat
patch.bat C:\path\to\DJIFly.apk DJIFly-linkctl.apk
```

Install (a re-signed package cannot update over the vendor signature, so
remove the stock app first):

```sh
adb uninstall dji.go.v5
adb install DJIFly-linkctl.apk
```

Keep `linkctl.keystore` next to the output — all future builds must use the
same key to install as updates.

## What the patcher changes

- Appends exactly three components to your binary manifest:
  `dev.rcn3.linkctl.BootProvider` (not exported, starts the module),
  `dev.rcn3.linkctl.ControlActivity` (launcher screen), and
  `dev.rcn3.linkctl.OverlayService` (floating toggle).
- Adds the payload as the next free `classesN.dex` and the native hook as
  `lib/arm64-v8a/liblinkctl_hook.so`.
- Drops the old signature files, zipaligns, and signs with your key.
- **Refuses already-patched APKs** instead of duplicating components.
- Copies every other zip member as a raw compressed stream — a 700 MB APK
  patches in seconds and untouched members stay byte-identical:

```sh
python3 scripts/compare-apks.py stock.apk DJIFly-linkctl.apk
# OK: only the manifest, payload dex and signatures differ
```

## How the module works

At flight-app start it writes a short region burst. First choice is an
injected native hook that emits through the flight app's own SDK send
function (learning the record route from live traffic, then forwarding
every host packet unchanged). If the hook can't install, it falls back in
order to: a write-only USB-accessory handle, a duplicated descriptor of the
accessory the host already opened, the loopback link port
(`127.0.0.1:40009`), and the abstract socket (`/duss/mb/0x205`).

The burst is `arm, guard, region, region, arm`, twice, 30 ms apart (200 ms
between rounds). Worldwide is re-applied every minute; Europe stops the
automatic cycle. The mode persists in the app's preferences. The module
never reads link traffic, never opens the network, and `--local` makes that
contract explicit (remote payload URLs are refused).

## Control

Tap the floating **FCC/CE** toggle on the flight screen, open the
**Link Control** launcher screen, or broadcast while the app runs:

```sh
adb shell am broadcast -a dev.rcn3.linkctl.CONTROL --es mode fcc
adb shell am broadcast -a dev.rcn3.linkctl.CONTROL --es mode ce
adb shell am broadcast -a dev.rcn3.linkctl.CONTROL --es mode off
adb logcat -s LinkCtl
```

## Verification (all offline)

```sh
./scripts/verify.sh
```

Five stages: payload build → class allowlist (only `dev.rcn3.linkctl.*`) →
byte-exact frame vectors → AXML round-trip/injection tests → end-to-end
fixture patch + sign + verify. The native hook was additionally exercised
on a live Android aarch64 process against a stand-in SDK export, and the
full burst was captured on an emulator. See [docs/VERIFY.md](docs/VERIFY.md).

## Safety and legal

Radio limits are set by law — only select a region you may legally operate
in; selecting one grants no licence. Signature-dependent features (some
maps/payments) may stop working in the re-signed build. If a firmware
update changes the link protocol, restore the stock app. Not affiliated
with or endorsed by DJI; DJI and DJI Fly are their owner's trademarks.

## Layout

```
patcher/patchtool/axml.py        binary manifest reader/writer
patcher/patchtool/zipwriter.py   raw-stream zip rewriter
patcher/patchtool/apkrewrite.py  manifest + payload + native-lib rewrite
patcher/patchtool/signing.py     zipalign + apksigner (Linux/Windows)
patcher/patchtool/cli.py         entry point (--local supported)
payload/src/                     injected Java module
native/                          link hook (C, aarch64 + host builds)
prebuilt/                        built payload.dex + liblinkctl_hook.so
scripts/verify.sh                self-contained verification suite
scripts/compare-apks.py          stock-vs-patched member diff
docs/VERIFY.md                   what is verified, and how to reproduce
```
