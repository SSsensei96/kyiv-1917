@echo off
setlocal
cd /d "%~dp0"
set "PY=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -c "import sys; assert sys.version_info >= (3,10)" >nul 2>nul
if errorlevel 1 (
 echo Python 3.10 or newer is needed. See README.md for terminal commands.
 pause
 exit /b 1
)
echo Kyiv 1917 - Gemini Helium
echo 1  Check all inputs offline
echo 2  Pilot - send one pending group with a new key
echo 3  Run or resume all pending groups with a new key
echo 4  Export the current report offline
echo 5  Create a local Batch API input file only
echo 6  Import a downloaded Gemini Batch JSONL file offline
choice /C 123456 /N /M "Choose 1-6: "
if errorlevel 6 goto importfile
if errorlevel 5 goto batchfile
if errorlevel 4 goto report
if errorlevel 3 goto full
if errorlevel 2 goto pilot
"%PY%" helium.py check
goto finish
:pilot
"%PY%" helium.py pilot
goto finish
:full
"%PY%" helium.py run
goto finish
:report
"%PY%" helium.py report
goto finish
:batchfile
"%PY%" helium.py batch
goto finish
:importfile
set /p "INPUTFILE=Path to downloaded JSONL without quotes: "
"%PY%" helium.py import "%INPUTFILE%"
:finish
pause
