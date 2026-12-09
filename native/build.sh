#!/bin/sh
# Builds native/liblinkctl_hook.so and copies it to prebuilt/.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
SDK=${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Android/Sdk}}
CC=""
for cand in "$SDK"/ndk/*/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android24-clang \
            "$SDK"/ndk/*/toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android24-clang; do
    [ -x "$cand" ] && CC="$cand"
done
if [ -z "$CC" ]; then
    echo "error: aarch64 clang not found (install the Android NDK)" >&2
    exit 1
fi
mkdir -p "$ROOT/prebuilt"
"$CC" -O2 -fPIC -shared -o "$ROOT/native/liblinkctl_hook.so" "$ROOT/native/linkctl_hook.c" -ldl
cp "$ROOT/native/liblinkctl_hook.so" "$ROOT/prebuilt/liblinkctl_hook.so"
echo "wrote $ROOT/prebuilt/liblinkctl_hook.so ($(wc -c < "$ROOT/prebuilt/liblinkctl_hook.so") bytes)"
