@echo off
setlocal
pushd "%~dp0"
echo Sehat Guru - First-time desktop setup
set PYTHONUTF8=1
if exist ".venv\Scripts\python.exe" goto deps
where py.exe >nul 2>nul
if errorlevel 1 goto fallback
for %%V in (3.12 3.11 3.13 3.14 3.10) do (
  py -%%V -c "import sys; assert sys.maxsize > 2**32" >nul 2>nul
  if not errorlevel 1 (
    py -%%V -m venv .venv
    if not errorlevel 1 goto deps
  )
)
:fallback
python -c "import sys; assert (3,10) <= sys.version_info[:2] <= (3,14) and sys.maxsize > 2**32" >nul 2>nul
if errorlevel 1 goto needpy
python -m venv .venv
if errorlevel 1 goto failed
:deps
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --only-binary=:all: -r "app\requirements.txt"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import numpy,PIL,onnxruntime; from PyQt5 import QtWidgets; print('Desktop packages ready')"
if errorlevel 1 goto failed
echo Setup complete.
if /i not "%~1"=="auto" pause
popd
exit /b 0
:needpy
echo Install 64-bit Python 3.12 or 3.11 with the launcher and Add to PATH enabled.
:failed
echo Setup incomplete. See START_HERE.txt for help.
if /i not "%~1"=="auto" pause
popd
exit /b 1
