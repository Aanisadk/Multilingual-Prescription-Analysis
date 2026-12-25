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
echo Sehat Guru 8 - desktop benchmark. Uses fictional data only.
".venv\Scripts\python.exe" "app\benchmark.py" --desktop
if errorlevel 1 echo Test incomplete. Check setup and start Ollama for the live test.
pause
popd
