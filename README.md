# rc-n3 link control patcher

A small, self-contained patcher that adds a link-region control module to a
copy of the DJI Fly application you already own.  The patcher ships no
vendor code: it edits your APK, injects a module built from the sources in
this repository, and re-signs the result with a key you control.

The injected module can switch the radio link region of an RC-N3 controller
between the worldwide (FCC) and European (CE) profiles, and keeps the
worldwide profile applied while the flight application runs.

## What the module does

* At application start it writes a short burst of region frames.  First
  choice is the injected link hook, which writes through the flight
  application's own SDK send function; failing that, the module falls back
  to the flight application's **local** link endpoints:
  * loopback TCP `127.0.0.1:40009`,
  * abstract unix socket `/duss/mb/0x205` (Android 10+),
  * a write-only handle on the USB accessory the flight application already
    owns (512-byte `0x55 0xCC` records, route `0x49 0x57`).
* It never reads link traffic, never opens a second USB reader, and never
  touches the network.
* The burst is `arm, guard, region, region, arm`, repeated twice, 30 ms
  between frames and 200 ms between rounds.
* Worldwide (FCC) is applied on start and re-applied once a minute; Europe
  (CE) can be selected and stops the automatic re-apply cycle until changed.

## Requirements

* Linux/macOS with Python 3.9+.
* A JDK (for `keytool`; `apksigner` needs Java too).
* Android SDK build-tools (`zipalign`, `apksigner`, `d8`) — set
  `ANDROID_HOME` or have `~/Android/Sdk` populated.
* The official DJI Fly APK, obtained by you (for example from the vendor's
  own download page).  Nothing vendor-authored is distributed here.

## Build the payload

```sh
./payload/build.sh          # writes prebuilt/payload.dex
```

The dex is built from `payload/src` with `javac --release 8` and `d8
--min-api 24`.  It contains only `dev.rcn3.linkctl.*` classes; see
`docs/VERIFY.md` for the checks that enforce this.

## Patch an APK

```sh
cd patcher
python3 -m patchtool.cli /path/to/DJIFly.apk --out DJIFly-linkctl.apk
```

The patcher:

1. parses the binary manifest and appends exactly two components:
   * `dev.rcn3.linkctl.BootProvider` (`authorities=dev.rcn3.linkctl.bootstrap`,
     not exported) — starts the module with the host process;
   * `dev.rcn3.linkctl.ControlActivity` (label **Link Control**, launcher) —
     the control screen;
2. adds the payload as the next free `classesN.dex`;
3. removes the vendor signature files, aligns the archive and signs it with
   `linkctl.keystore` (created next to the output on first use).

Unchanged zip members are copied as raw compressed streams, so patching a
700 MB APK takes a few seconds and every untouched member stays
byte-identical.  Check that with:

```sh
python3 scripts/compare-apks.py stock.apk DJIFly-linkctl.apk
```

The command fails if anything other than the manifest, the payload dex and
the signature files differs.

### Install

A re-signed package cannot be installed over the vendor signature, so
uninstall the stock app first:

```sh
adb uninstall dji.go.v5
adb install DJIFly-linkctl.apk
```

Keep `linkctl.keystore`: later builds must be signed with the same key to
install as an update.

## Control

The **Link Control** launcher icon opens a screen with the current mode,
the last burst result and three actions:

| Action | Effect |
| --- | --- |
| Weekly / FCC region | apply worldwide profile now and every minute |
| Europe / CE region | apply European profile, stop automatic re-apply |
| Automatic off | stop automatic re-apply without changing the region |

The mode survives restarts (stored in the application's preferences).

The same controls are available over a local broadcast while the flight
application is running:

```sh
adb shell am broadcast -a dev.rcn3.linkctl.CONTROL --es mode fcc
adb shell am broadcast -a dev.rcn3.linkctl.CONTROL --es mode ce
adb shell am broadcast -a dev.rcn3.linkctl.CONTROL --es mode off
```

Status is logged under the `LinkCtl` tag:

```sh
adb logcat -s LinkCtl
```

## Safety and legal

* Radio transmit limits are set by law in most countries.  Only select a
  region you are legally allowed to operate in.  Selecting a region does
  not grant you a licence; you remain responsible for compliance.
* The patched build communicates with the vendor's servers exactly as the
  original does, but it is re-signed, so features that depend on the
  original signature (for example some map or payment tie-ins) may stop
  working.
* Firmware updates from the vendor may change the link protocol.  If a
  burst no longer has any effect, restore the stock application.
* This project is not affiliated with or endorsed by DJI.  DJI and DJI Fly
  are trademarks of their respective owner.

## Layout

```
patcher/patchtool/axml.py       binary manifest reader/writer
patcher/patchtool/apkrewrite.py zip rewrite (manifest + payload dex)
patcher/patchtool/signing.py    zipalign + apksigner helpers
patcher/patchtool/cli.py        command line entry point
payload/src/                    injected module sources
payload/tests/                  offline frame checks
prebuilt/payload.dex            built module (regenerate with build.sh)
scripts/verify.sh               self-contained verification suite
scripts/compare-apks.py         stock-vs-patched member diff
docs/VERIFY.md                  what is verified, and how to reproduce
```
