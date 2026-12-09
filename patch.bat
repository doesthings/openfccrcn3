@echo off
rem Patch a DJI Fly APK. Usage: patch.bat C:\path\to\DJIFly.apk [out.apk]
setlocal
set ROOT=%~dp0
if "%~1"=="" ( echo Usage: patch.bat ^<stock.apk^> [out.apk] & exit /b 2 )
set APK=%~1
set OUT=%~2
if "%OUT%"=="" set OUT=
pushd "%ROOT%patcher"
if "%OUT%"=="" (
  python -m patchtool.cli "%APK%" --local
) else (
  python -m patchtool.cli "%APK%" --out "%OUT%" --local
)
popd
endlocal
