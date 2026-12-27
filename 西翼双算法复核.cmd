@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
"skills\3dmine-control\runtime\python.exe" -B -I -X utf8 "examples\yunxiu\west_check.py" --summary
set "rc=%errorlevel%"
popd
if /I not "%~1"=="--no-pause" pause
exit /b %rc%
