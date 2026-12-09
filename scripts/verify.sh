#!/bin/sh
# Self-contained verification suite.  Needs python3, a JDK and Android
# build-tools; does not need (or touch) any vendor APK.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

SDK=${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Android/Sdk}}
JAR=""
for jar in "$SDK"/platforms/android-*/android.jar; do
    [ -f "$jar" ] && JAR="$jar"
done
for tool in aapt2 d8 zipalign apksigner; do
    found=""
    for cand in "$SDK"/build-tools/*/"$tool"; do
        [ -x "$cand" ] && found="$cand"
    done
    if [ -z "$found" ]; then
        echo "error: $tool not found under $SDK/build-tools" >&2
        exit 1
    fi
done
[ -n "$JAR" ] || { echo "error: android.jar not found" >&2; exit 1; }

echo "== 1/5 payload dex"
./payload/build.sh >/dev/null
echo "   ok ($(wc -c < prebuilt/payload.dex) bytes)"

echo "== 2/5 payload class set"
DEXDUMP=$(dirname "$(ls "$SDK"/build-tools/*/d8 | tail -1)")/dexdump
CLASSES=$("$DEXDUMP" -f prebuilt/payload.dex | grep "Class descriptor" | sed "s/.*: '//;s/;'//" | sort)
printf '%s\n' "$CLASSES"
for cls in \
    Ldev/rcn3/linkctl/BootProvider \
    Ldev/rcn3/linkctl/ControlActivity \
    Ldev/rcn3/linkctl/LinkControl \
    Ldev/rcn3/linkctl/Region \
    Ldev/rcn3/linkctl/Duml \
    Ldev/rcn3/linkctl/RcLinkEnvelope \
    Ldev/rcn3/linkctl/AoaChannel \
    Ldev/rcn3/linkctl/FdChannel \
    Ldev/rcn3/linkctl/IpcChannel \
    Ldev/rcn3/linkctl/Channels; do
    printf '%s\n' "$CLASSES" | grep -qx "$cls" || { echo "missing $cls" >&2; exit 1; }
done
if printf '%s\n' "$CLASSES" | grep -vqE '^Ldev/rcn3/linkctl/'; then
    echo "error: payload contains classes outside the module package" >&2
    printf '%s\n' "$CLASSES" | grep -vE '^Ldev/rcn3/linkctl/'
    exit 1
fi
echo "   ok"

echo "== 3/5 frame vectors"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
javac --release 8 -cp "$JAR" -d "$WORK" \
    payload/src/dev/rcn3/linkctl/Duml.java \
    payload/src/dev/rcn3/linkctl/Region.java \
    payload/src/dev/rcn3/linkctl/RcLinkEnvelope.java \
    payload/tests/dev/rcn3/linkctl/FrameTest.java 2>/dev/null
java -cp "$WORK" dev.rcn3.linkctl.FrameTest

echo "== 4/5 manifest rewrite"
PYTHONPATH="$ROOT/patcher" python3 -m unittest discover -s patcher/tests -t patcher -v

echo "== 5/5 end-to-end patch of a fixture APK"
AAPT2=$(ls "$SDK"/build-tools/*/aapt2 | tail -1)
FIXTURE="$WORK/fixture.apk"
"$AAPT2" link -o "$FIXTURE" --manifest tests/fixtures/AndroidManifest.xml -I "$JAR"
(cd patcher && python3 -m patchtool.cli "$FIXTURE" --keystore "$WORK/test.keystore" --out "$WORK/patched.apk")
APKSIGNER=$(ls "$SDK"/build-tools/*/apksigner | tail -1)
"$APKSIGNER" verify "$WORK/patched.apk"
"$AAPT2" dump xmltree --file AndroidManifest.xml "$WORK/patched.apk" | grep -q "dev.rcn3.linkctl.BootProvider"
"$AAPT2" dump xmltree --file AndroidManifest.xml "$WORK/patched.apk" | grep -q "dev.rcn3.linkctl.ControlActivity"
python3 - "$WORK/patched.apk" <<'PY'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
names = z.namelist()
dexes = [n for n in names if n.startswith("classes") and n.endswith(".dex")]
assert dexes, names
assert z.testzip() is None
assert all(z.read(n)[:4] == b"dex\n" for n in dexes)
print("   ok (%s, zip intact)" % ",".join(dexes))
PY

echo
echo "all checks passed"
