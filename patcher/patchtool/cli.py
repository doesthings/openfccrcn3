"""Patch a stock flight-app APK with the link-control module.

Usage:
    python -m patchtool.cli path/to/official.apk [--keystore KEY] [--out OUT.apk]

The official APK must be obtained by you; nothing vendor-authored is ever
included here.  Uninstall the stock app first: a re-signed package cannot be
updated over the original signature.
"""
from __future__ import annotations

import argparse
import os
import sys

from . import apkrewrite, signing


def main(argv=None):
    parser = argparse.ArgumentParser(prog="linkctl-patch", description=__doc__.splitlines()[0])
    parser.add_argument("apk", help="stock APK obtained by you")
    parser.add_argument("--payload", help="payload dex (default: prebuilt/payload.dex)")
    parser.add_argument("--keystore", help="signing keystore (created next to the output if missing)")
    parser.add_argument("--key-password", default="linkctl-change-me")
    parser.add_argument("--key-alias", default="linkctl")
    parser.add_argument("--out", help="output APK path")
    parser.add_argument("--no-sign", action="store_true", help="rewrite only, do not align/sign")
    parser.add_argument("--local", action="store_true",
                        help="local-only mode: the patcher makes no network calls in any mode; "
                             "this flag asserts that contract and refuses payloads fetched from URLs")
    args = parser.parse_args(argv)

    here = os.path.dirname(os.path.abspath(__file__))  # patchtool/
    repo = os.path.dirname(here)  # patcher/
    root = os.path.dirname(repo)  # repo root
    payload = args.payload or os.path.join(root, "prebuilt", "payload.dex")
    if args.local and (payload.startswith("http://") or payload.startswith("https://")):
        print("error: --local refuses remote payload URLs", file=sys.stderr)
        return 2
    if not os.path.isfile(payload):
        print("payload dex missing: %s\nbuild it with payload/build.sh" % payload, file=sys.stderr)
        return 2

    out = args.out or os.path.splitext(args.apk)[0] + "-linkctl.apk"

    try:
        native_lib = os.path.join(root, "prebuilt", "liblinkctl_hook.so")
        rewritten = apkrewrite.patch_apk(args.apk, payload, out, native_lib_path=native_lib)
        if not args.no_sign:
            keystore = args.keystore or os.path.join(os.path.dirname(os.path.abspath(out)), "linkctl.keystore")
            signing.ensure_keystore(keystore, args.key_password, args.key_alias)
            signing.align_and_sign(rewritten, keystore, args.key_password, args.key_alias)
            signing.verify(rewritten)
            print("signed and verified: %s" % rewritten)
        else:
            print("unsigned rewrite: %s" % rewritten)
    except (apkrewrite.ApkError, signing.SignError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
