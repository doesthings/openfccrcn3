# Builds the native hook on Windows (NDK clang).
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Sdk = $env:ANDROID_HOME
if (-not $Sdk) { $Sdk = $env:ANDROID_SDK_ROOT }
if (-not $Sdk) { $Sdk = Join-Path $env:LOCALAPPDATA "Android\Sdk" }
$Clang = Get-ChildItem -Path (Join-Path $Sdk "ndk\*\toolchains\llvm\prebuilt\windows-x86_64\bin\aarch64-linux-android24-clang.exe") -ErrorAction SilentlyContinue | Select-Object -Last 1 -ExpandProperty FullName
if (-not $Clang) { throw "aarch64 clang not found - install the Android NDK" }
New-Item -ItemType Directory -Force (Join-Path $Root "prebuilt") | Out-Null
& $Clang -O2 -fPIC -shared -o (Join-Path $Root "native\liblinkctl_hook.so") (Join-Path $Root "native\linkctl_hook.c") -ldl
Copy-Item (Join-Path $Root "native\liblinkctl_hook.so") (Join-Path $Root "prebuilt\liblinkctl_hook.so") -Force
Write-Host "wrote prebuilt\liblinkctl_hook.so"
