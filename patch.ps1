# Patch a DJI Fly APK on Windows.  Requires Python 3.9+, a JDK (keytool +
# apksigner), and Android SDK build-tools (ANDROID_HOME or %LOCALAPPDATA%\Android\Sdk).
param(
    [Parameter(Mandatory=$true)][string]$Apk,
    [string]$Out = "",
    [string]$Payload = "",
    [switch]$Local
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $Payload) { $Payload = Join-Path $Root "prebuilt\payload.dex" }
$argsList = @("-m", "patchtool.cli", $Apk, "--payload", $Payload)
if ($Out) { $argsList += @("--out", $Out) }
if ($Local) { $argsList += "--local" }
Push-Location (Join-Path $Root "patcher")
python @argsList
Pop-Location
