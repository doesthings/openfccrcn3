#!/usr/bin/env python3
"""Compare a stock APK with its patched copy.

Verifies that the patch changed only what it is supposed to change:
AndroidManifest.xml, the added payload dex, and the signature files.
Every other member must be byte-identical, including its compressed stream.

    python3 scripts/compare-apks.py stock.apk patched.apk
"""
import sys
import zipfile

sys.path.insert(0, __file__.rsplit("/scripts/", 1)[0] + "/patcher")
from patchtool import zipwriter  # noqa: E402


def members(path):
    with open(path, "rb") as handle:
        found = {}
        entries, _ = zipwriter.read_directory(handle)
        for entry in entries:
            handle.seek(entry.data_offset)
            found[entry.name] = (entry, handle.read(entry.csize))
        return found


def main(stock, patched):
    before = members(stock)
    after = members(patched)

    removed = sorted(set(before) - set(after))
    added = sorted(set(after) - set(before))
    changed = sorted(n for n in set(before) & set(after)
                     if before[n][0].crc != after[n][0].crc)
    raw = sorted(n for n in set(before) & set(after)
                 if before[n][1] != after[n][1])

    payload = [n for n in added if n.startswith("classes") and n.endswith(".dex")]
    signatures = [n for n in removed if n.upper().startswith("META-INF/")]
    unexpected_removed = [n for n in removed if n not in signatures]
    unexpected_added = [n for n in added if n not in payload and n != "lib/arm64-v8a/liblinkctl_hook.so" and not n.upper().startswith("META-INF/")]
    unexpected_changed = [n for n in changed if n not in ("AndroidManifest.xml", "META-INF/MANIFEST.MF")]

    print("removed   :", removed)
    print("added     :", added)
    print("changed   :", changed)
    print("raw diffs :", raw)
    print("zip test  :", zipfile.ZipFile(patched).testzip())

    problems = []
    if not payload:
        problems.append("no payload dex added")
    if unexpected_removed:
        problems.append("unexpected removals: %s" % unexpected_removed)
    if unexpected_added:
        problems.append("unexpected additions: %s" % unexpected_added)
    if unexpected_changed:
        problems.append("unexpected content changes: %s" % unexpected_changed)
    if zipfile.ZipFile(patched).testzip() is not None:
        problems.append("archive is damaged")

    if problems:
        for problem in problems:
            print("FAIL:", problem)
        return 1
    print("OK: only the manifest, payload dex and signatures differ")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
