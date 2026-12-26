@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUSERBASE="
set "TCL_LIBRARY="
set "TK_LIBRARY="
set "TCLLIBPATH="
set "P=%~dp0skills\3dmine-control\runtime\python.exe"
if not exist "%P%" goto :missing
if not exist "%~dp0manage.py" goto :missing
"%P%" -I -B -X utf8 "%~dp0manage.py" mcp-setup
set "status=%errorlevel%"
if "%status%"=="0" if "mcp-setup"=="open" exit /b 0
pause
exit /b %status%
:missing
echo 请把整个 ZIP 解压至本地新目录，保留 skills 文件夹，然后再运行。
pause
exit /b 2
