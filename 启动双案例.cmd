@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
set "P=%~dp0skills\3dmine-control\runtime\python.exe"
set "S=%~dp0examples\dual\start.py"
if not exist "%P%" goto missing
if not exist "%S%" goto missing
if not exist "%~dp0矿山模型工作台.exe" goto missing
if /i "%~1"=="--check" goto check
if not "%~1"=="" exit /b 2
"%P%" -I -B -X utf8 "%S%"
if not errorlevel 1 exit /b 0
pause
exit /b 2
:check
"%P%" -I -B -X utf8 "%S%" --check
exit /b %errorlevel%
:missing
echo 请完整解压 Windows 发行包并更新至 2.9.16-r11，保留 skills 和 examples 目录。
if /i not "%~1"=="--check" pause
exit /b 2
