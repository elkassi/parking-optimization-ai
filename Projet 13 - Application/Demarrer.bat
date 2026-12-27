@echo off
setlocal
cd /d "%~dp0"
set "PARKING_PY=.venv\Scripts\python.exe"
if exist "%PARKING_PY%" goto dependencies
echo Preparation de l'environnement Python du Projet 13...
where py >nul 2>nul
if errorlevel 1 goto python
py -3.13 --version >nul 2>nul
if errorlevel 1 (py -3 -m venv ".venv") else (py -3.13 -m venv ".venv")
goto created
:python
python -m venv ".venv"
:created
if errorlevel 1 goto failed
:dependencies
"%PARKING_PY%" -c "import sys; sys.exit(sys.version_info < (3, 12))"
if errorlevel 1 goto python_version
set "REQ=requirements.txt"
if /i "%~1"=="--installer-v3" (
    set "REQ=requirements-mlflow.txt"
    "%PARKING_PY%" -c "import sys; from importlib.metadata import version; sys.exit(version('mlflow').split('.')[0] != '3')" >nul 2>nul
    if errorlevel 1 goto install
)
"%PARKING_PY%" -c "import sys, ezdxf, shapely, ortools, streamlit, plotly, reportlab, fastapi, uvicorn, python_multipart, cv2, yaml, sklearn, joblib; sys.exit(sklearn.__version__ != '1.10.0' or tuple(map(int,streamlit.__version__.split('.')[:2])) < (1,68))" >nul 2>nul
if not errorlevel 1 goto run
:install
"%PARKING_PY%" -m ensurepip --upgrade
if errorlevel 1 goto failed
"%PARKING_PY%" -m pip install --disable-pip-version-check -r "%REQ%"
if errorlevel 1 goto failed
:run
if /i "%~1"=="--installer-v3" exit /b 0
if /i "%~1"=="--avec-parkform" start "Parkform" "%ComSpec%" /d /c call "Ouvrir Parkform.bat"
curl.exe --max-time 2 --fail --silent "http://127.0.0.1:8515/_stcore/health" >nul 2>nul
if not errorlevel 1 (
    start "" "http://127.0.0.1:8515"
    exit /b 0
)
echo L'application s'ouvre sur http://127.0.0.1:8515
"%PARKING_PY%" -m streamlit run app.py --server.headless false
if errorlevel 1 goto failed
exit /b 0
:python_version
echo Python 3.12 minimum requis pour le modele. Installez Python 3.13,
echo renommez le dossier .venv existant, puis relancez ce fichier.
pause
exit /b 1

:failed
echo Echec du demarrage. Verifiez Python 3.12 ou plus recent et le message ci-dessus.
pause
exit /b 1
