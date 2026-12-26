@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
    echo Ouvrez d'abord Parkform avec "Ouvrir Parkform.bat" pour installer les dependances.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" verifier_api.py
set "RESULT=%ERRORLEVEL%"
if /i not "%~1"=="--sans-pause" pause
exit /b %RESULT%
