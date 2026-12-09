"""Rewrite an APK: swap the manifest and add the payload dex.

Unchanged members are copied as raw compressed streams, so the patched
archive differs from the original only in the manifest, the payload dex and
the signature files.
"""
from __future__ import annotations

import os
import zipfile

from . import axml, zipwriter

PROVIDER_CLASS = "dev.rcn3.linkctl.BootProvider"
ACTIVITY_CLASS = "dev.rcn3.linkctl.ControlActivity"
AUTHORITY = "dev.rcn3.linkctl.bootstrap"
LABEL = "Link Control"
SERVICE_CLASS = "dev.rcn3.linkctl.OverlayService"
NATIVE_LIBRARY = "liblinkctl_hook.so"
NATIVE_ENTRY = "lib/arm64-v8a/liblinkctl_hook.so"

SIGNATURE_SUFFIXES = (".SF", ".RSA", ".DSA", ".EC")


class ApkError(RuntimeError):
    pass


def next_dex_name(names):
    if "classes.dex" not in names:
        return "classes.dex"
    i = 2
    while "classes%d.dex" % i in names:
        i += 1
    return "classes%d.dex" % i


def is_signature_file(name):
    upper = name.upper()
    if not upper.startswith("META-INF/"):
        return False
    if upper.endswith(SIGNATURE_SUFFIXES):
        return True
    return upper == "META-INF/MANIFEST.MF"


def patch_apk(source_path, payload_dex_path, output_path=None, verbose=True, native_lib_path=None):
    if not os.path.isfile(source_path):
        raise ApkError("source APK not found: %s" % source_path)
    if not os.path.isfile(payload_dex_path):
        raise ApkError("payload dex not found: %s" % payload_dex_path)

    with zipfile.ZipFile(source_path, "r") as zin:
        names = zin.namelist()
        if "AndroidManifest.xml" not in names:
            raise ApkError("no AndroidManifest.xml in %s" % source_path)
        manifest = zin.read("AndroidManifest.xml")
        if axml.has_components(manifest, PROVIDER_CLASS, AUTHORITY, ACTIVITY_CLASS, SERVICE_CLASS):
            raise ApkError("input APK already contains the link-control module")

    patched_manifest = axml.inject_components(
        manifest, PROVIDER_CLASS, AUTHORITY, ACTIVITY_CLASS, LABEL, SERVICE_CLASS)
    dex_name = next_dex_name(set(names))
    with open(payload_dex_path, "rb") as handle:
        dex_bytes = handle.read()

    if output_path is None:
        base, ext = os.path.splitext(source_path)
        output_path = base + "-linkctl" + (ext or ".apk")

    drop = {name for name in names if is_signature_file(name)}
    replace = {"AndroidManifest.xml": (patched_manifest, zipfile.ZIP_DEFLATED)}
    add = [(dex_name, dex_bytes, zipfile.ZIP_DEFLATED)]
    if native_lib_path and os.path.isfile(native_lib_path):
        with open(native_lib_path, "rb") as handle:
            add.append((NATIVE_ENTRY, handle.read(), zipfile.ZIP_DEFLATED))

    zipwriter.rewrite(source_path, output_path, replace=replace, drop=drop, add=add)

    if verbose:
        print("wrote %s (manifest +%d bytes, added %s, raw-copied %d members)" % (
            output_path, len(patched_manifest) - len(manifest), dex_name,
            len(names) - len(drop) - 1))
    return output_path
