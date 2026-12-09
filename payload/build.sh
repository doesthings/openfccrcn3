#!/bin/sh
# Compiles the payload sources into prebuilt/payload.dex.
# Requires a JDK and the Android SDK build-tools (d8).
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
SRC="$ROOT/payload/src"
OUT="$ROOT/prebuilt"
WORK="$ROOT/payload/build"
mkdir -p "$OUT" "$WORK/classes" "$WORK/dex"

ANDROID_JAR=""
for sdk in "${ANDROID_HOME:-}" "${ANDROID_SDK_ROOT:-}" "$HOME/Android/Sdk"; do
    [ -n "$sdk" ] || continue
    for jar in "$sdk"/platforms/android-*/android.jar; do
        [ -f "$jar" ] && ANDROID_JAR="$jar"
    done
    [ -n "$ANDROID_JAR" ] && break
done
if [ -z "$ANDROID_JAR" ]; then
    echo "error: android.jar not found (set ANDROID_HOME)" >&2
    exit 1
fi

D8=""
for sdk in "${ANDROID_HOME:-}" "${ANDROID_SDK_ROOT:-}" "$HOME/Android/Sdk"; do
    [ -n "$sdk" ] || continue
    for cand in "$sdk"/build-tools/*/d8; do
        [ -x "$cand" ] && D8="$cand"
    done
    [ -n "$D8" ] && break
done
if [ -z "$D8" ]; then
    echo "error: d8 not found (install Android build-tools)" >&2
    exit 1
fi

rm -rf "$WORK/classes" "$WORK/dex"
mkdir -p "$WORK/classes" "$WORK/dex"

find "$SRC" -name '*.java' > "$WORK/sources.txt"
javac --release 8 -cp "$ANDROID_JAR" -d "$WORK/classes" @"$WORK/sources.txt"
# d8 wants class files; the output directory must already exist.
"$D8" --min-api 24 --output "$WORK/dex" $(find "$WORK/classes" -name '*.class')
cp "$WORK/dex/classes.dex" "$OUT/payload.dex"
echo "wrote $OUT/payload.dex ($(wc -c < "$OUT/payload.dex") bytes)"
