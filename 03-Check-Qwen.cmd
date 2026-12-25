@echo off
setlocal
pushd "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" (
 echo First run 02-Start-Sehat-Guru.cmd.
 pause
 popd
 exit /b 1
)
echo Running six synthetic examples locally. Ollama must be open.
echo This can take several minutes. Results will be saved beside this file.
".venv\Scripts\python.exe" "app\page_check.py"
pause
popd
