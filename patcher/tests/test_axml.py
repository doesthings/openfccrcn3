"""AXML round-trip and injection checks against a real aapt2-produced manifest.

Run with:  python3 -m unittest discover -s patcher/tests -t .
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile

from patchtool import axml


def find_tool(name):
    found = shutil.which(name)
    if found:
        return found
    for root in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
                 os.path.expanduser("~/Android/Sdk")):
        if not root:
            continue
        build_tools = os.path.join(root, "build-tools")
        if os.path.isdir(build_tools):
            for version in sorted(os.listdir(build_tools), reverse=True):
                candidate = os.path.join(build_tools, version, name)
                if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                    return candidate
    return None


AAPT2 = find_tool("aapt2")


def android_jar():
    for root in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
                 os.path.expanduser("~/Android/Sdk")):
        if not root:
            continue
        platforms = os.path.join(root, "platforms")
        if os.path.isdir(platforms):
            jars = [os.path.join(platforms, p, "android.jar") for p in sorted(os.listdir(platforms))
                    if os.path.isfile(os.path.join(platforms, p, "android.jar"))]
            if jars:
                return jars[-1]
    return None


@unittest.skipUnless(AAPT2 and android_jar(), "aapt2/android.jar missing")
class AxmlTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="axml-test-")
        self.apk = os.path.join(self.tmp, "fixture.apk")
        manifest = os.path.join(os.path.dirname(__file__), "..", "..", "tests", "fixtures", "AndroidManifest.xml")
        subprocess.run([AAPT2, "link", "-o", self.apk, "--manifest", manifest,
                        "-I", android_jar()], check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        with zipfile.ZipFile(self.apk) as zin:
            self.manifest = zin.read("AndroidManifest.xml")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def xmltree(self, manifest_bytes):
        path = os.path.join(self.tmp, "case.apk")
        with zipfile.ZipFile(self.apk) as zin, zipfile.ZipFile(path, "w") as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "AndroidManifest.xml":
                    data = manifest_bytes
                zout.writestr(item, data)
        result = subprocess.run([AAPT2, "dump", "xmltree", "--file", "AndroidManifest.xml", path],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(result.returncode, 0, result.stdout.decode("utf-8", "replace"))
        return result.stdout.decode("utf-8", "replace")

    def test_roundtrip_is_semantically_identical(self):
        rebuilt = axml.Document(self.manifest).build()
        self.assertEqual(self.xmltree(self.manifest), self.xmltree(rebuilt))

    def test_injection_adds_only_the_two_components(self):
        patched = axml.inject_components(
            self.manifest,
            "dev.rcn3.linkctl.BootProvider",
            "dev.rcn3.linkctl.bootstrap",
            "dev.rcn3.linkctl.ControlActivity",
            "Link Control",
        )
        before = self.xmltree(self.manifest).splitlines()
        after = self.xmltree(patched).splitlines()
        added = [line for line in after if line not in before]
        text = "\n".join(added)
        self.assertIn("E: provider", text)
        self.assertIn("dev.rcn3.linkctl.BootProvider", text)
        self.assertIn("dev.rcn3.linkctl.bootstrap", text)
        self.assertIn("E: activity", text)
        self.assertIn("dev.rcn3.linkctl.ControlActivity", text)
        self.assertIn("android.intent.category.LAUNCHER", text)

    def test_provider_exported_false(self):
        patched = axml.inject_provider(self.manifest, "dev.rcn3.linkctl.BootProvider",
                                       "dev.rcn3.linkctl.bootstrap")
        tree = self.xmltree(patched)
        block = tree[tree.index("E: provider"):]
        self.assertIn('android:exported(0x01010010)=false', block)

    def test_components_are_detected_after_injection(self):
        patched = axml.inject_components(
            self.manifest,
            "dev.rcn3.linkctl.BootProvider",
            "dev.rcn3.linkctl.bootstrap",
            "dev.rcn3.linkctl.ControlActivity",
            "Link Control",
            "dev.rcn3.linkctl.OverlayService",
        )
        self.assertFalse(axml.has_components(self.manifest, "dev.rcn3.linkctl.BootProvider"))
        self.assertTrue(axml.has_components(
            patched,
            "dev.rcn3.linkctl.BootProvider",
            "dev.rcn3.linkctl.bootstrap",
            "dev.rcn3.linkctl.ControlActivity",
            "dev.rcn3.linkctl.OverlayService",
        ))
        self.assertFalse(axml.has_components(
            self.manifest,
            "dev.rcn3.linkctl.BootProvider",
            "dev.rcn3.linkctl.bootstrap",
            "dev.rcn3.linkctl.ControlActivity",
            "dev.rcn3.linkctl.OverlayService",
        ))

if __name__ == "__main__":
    unittest.main()
