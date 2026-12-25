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
echo Sehat Guru 8 - Local image test. Uses fictional data only.
".venv\Scripts\python.exe" "app\speed_study.py" --live-image
if errorlevel 1 echo Test incomplete. Check Ollama and qwen3.5:4b.
pause
popd
