"""Align and sign a rewritten APK."""
from __future__ import annotations

import os
import shutil
import subprocess


class SignError(RuntimeError):
    pass


def find_tool(name):
    found = shutil.which(name)
    if found:
        return found
    roots = []
    for env in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        value = os.environ.get(env)
        if value:
            roots.append(value)
    roots.append(os.path.expanduser("~/Android/Sdk"))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        roots.append(os.path.join(local, "Android", "Sdk"))
    for root in roots:
        build_tools = os.path.join(root, "build-tools")
        if os.path.isdir(build_tools):
            for version in sorted(os.listdir(build_tools), reverse=True):
                candidate = os.path.join(build_tools, version, name)
                if os.path.isfile(candidate + ".exe"):
                    return candidate + ".exe"
                if os.path.isfile(candidate + ".bat"):
                    return candidate + ".bat"
                if os.path.isfile(candidate):
                    if os.name == "nt" or os.access(candidate, os.X_OK):
                        return candidate
    return None


def run(cmd, what):
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode != 0:
        raise SignError("%s failed:\n%s" % (what, result.stdout.decode("utf-8", "replace")))


def ensure_keystore(path, password="linkctl-change-me", alias="linkctl"):
    if os.path.isfile(path):
        return path
    keytool = shutil.which("keytool")
    if not keytool:
        raise SignError("keytool not found; install a JDK or pass --keystore")
    dname = "CN=LinkCtl, O=LinkCtl"
    run([keytool, "-genkeypair", "-keystore", path, "-storepass", password,
         "-keypass", password, "-alias", alias, "-keyalg", "RSA", "-keysize", "2048",
         "-validity", "36500", "-dname", dname], "keytool")
    return path


def align_and_sign(apk_path, keystore, password="linkctl-change-me", alias="linkctl"):
    zipalign = find_tool("zipalign")
    apksigner = find_tool("apksigner")
    if not zipalign:
        raise SignError("zipalign not found; install Android build-tools or set ANDROID_HOME")
    if not apksigner:
        raise SignError("apksigner not found; install Android build-tools or set ANDROID_HOME")

    directory = os.path.dirname(os.path.abspath(apk_path)) or "."
    stem, ext = os.path.splitext(os.path.basename(apk_path))
    aligned = os.path.join(directory, stem + "-aligned" + ext)
    signed = os.path.join(directory, stem + "-signed" + ext)

    run([zipalign, "-f", "-p", "4", apk_path, aligned], "zipalign")
    run([apksigner, "sign", "--ks", keystore, "--ks-pass", "pass:" + password,
         "--key-pass", "pass:" + password, "--ks-key-alias", alias,
         "--out", signed, aligned], "apksigner")
    os.replace(signed, apk_path)
    for leftover in (aligned,):
        try:
            os.remove(leftover)
        except OSError:
            pass
    return apk_path


def verify(apk_path):
    apksigner = find_tool("apksigner")
    if not apksigner:
        return False
    result = subprocess.run([apksigner, "verify", "--verbose", apk_path],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode != 0:
        raise SignError("signature check failed:\n%s" % result.stdout.decode("utf-8", "replace"))
    return True
