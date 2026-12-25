@echo off
setlocal
title Sehat Guru - Check this PC
echo ======================================================
echo   SEHAT GURU     /     PC CHECK
echo ======================================================
echo This check does not install or download anything.
echo.
echo [1] Windows and memory
powershell.exe -NoLogo -NoProfile -Command "try { $os = Get-CimInstance Win32_OperatingSystem -ErrorAction Stop; Write-Host $os.Caption $os.OSArchitecture; Write-Host 'RAM visible to Windows (GB):' ([math]::Round($os.TotalVisibleMemorySize / 1MB,1)) } catch { Write-Host 'RAM reading unavailable.' }"
echo.
echo [2] Python
where py.exe >nul 2>nul
if errorlevel 1 goto directpython
py -3 -c "import sys,struct; print('Python',sys.version.split()[0],struct.calcsize('P')*8,'bit')" 2>nul
if not errorlevel 1 goto ollama
:directpython
python -c "import sys,struct; print('Python',sys.version.split()[0],struct.calcsize('P')*8,'bit')" 2>nul
if errorlevel 1 echo Python not detected.
:ollama
echo.
echo [3] Ollama
where ollama.exe >nul 2>nul
if errorlevel 1 goto nocli
ollama --version
goto models
:nocli
echo Ollama command not found on PATH.
:models
echo.
echo [4] Local Qwen models
powershell.exe -NoLogo -NoProfile -Command "try { $data = Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 5 -ErrorAction Stop; $names = @($data.models | Where-Object { $_.name -like '*qwen*' } | ForEach-Object { $_.name }); if ($names.Count -eq 0) { Write-Host 'No Qwen model found' } else { Write-Host ($names -join ', ') }; if ($names -contains 'qwen3.5:4b') { Write-Host 'qwen3.5:4b is installed.' } else { Write-Host 'The required qwen3.5:4b tag is missing.' } } catch { Write-Host 'Local Ollama server unavailable. Open Ollama and run this check again.' }"
echo.
echo Done. You can take a screenshot of this window.
pause
