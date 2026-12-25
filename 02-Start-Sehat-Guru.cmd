@echo off
setlocal
title Sehat Guru
pushd "%~dp0"
set PYTHONUTF8=1
if not exist "app\main.py" goto extract
if not exist ".venv\Scripts\python.exe" goto setup
".venv\Scripts\python.exe" -c "import PIL, numpy, onnxruntime; from PyQt5 import QtWidgets" >nul 2>nul
if not errorlevel 1 goto start
:setup
call "Setup-Windows.cmd" auto
if errorlevel 1 goto fail
:start
".venv\Scripts\python.exe" "app\main.py"
if errorlevel 1 goto fail
popd
exit /b 0
:extract
echo Right-click the downloaded ZIP and choose Extract All. Open the extracted folder.
:fail
echo Please keep the error message on screen for troubleshooting.
pause
popd
exit /b 1
