@echo off
setlocal
pushd "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" (
  echo Run 02-Start-Sehat-Guru.cmd first.
  pause
  popd
  exit /b 1
)
echo Sehat Guru 8 - Printed examples. Uses fictional data only.
".venv\Scripts\python.exe" "app\image_study.py"
if errorlevel 1 echo Test incomplete. Check the Tesseract installation.
pause
popd
