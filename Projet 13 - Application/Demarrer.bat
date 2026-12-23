@echo off
setlocal
cd /d "%~dp0"
set "PARKING_PY=.venv\Scripts\python.exe"
if exist "%PARKING_PY%" goto dependencies
echo Preparation de l'environnement Python du Projet 13...
where py >nul 2>nul
if errorlevel 1 goto python
py -3 -m venv ".venv"
goto created
:python
python -m venv ".venv"
:created
if errorlevel 1 goto failed
:dependencies
"%PARKING_PY%" -c "import ezdxf, shapely, ortools, streamlit, plotly, reportlab, fastapi, uvicorn, multipart, cv2, yaml; assert tuple(map(int,streamlit.__version__.split('.')[:2])) >= (1,68)" >nul 2>nul
if not errorlevel 1 goto run
"%PARKING_PY%" -m ensurepip --upgrade
if errorlevel 1 goto failed
"%PARKING_PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
:run
curl.exe --max-time 2 --fail --silent "http://127.0.0.1:8515/_stcore/health" >nul 2>nul
if not errorlevel 1 (
    start "" "http://127.0.0.1:8515"
    exit /b 0
)
echo L'application s'ouvre sur http://127.0.0.1:8515
"%PARKING_PY%" -m streamlit run app.py --server.headless false
if errorlevel 1 goto failed
exit /b 0
:failed
echo Echec du demarrage. Verifiez que Python 3.11 ou plus recent est installe.
pause
exit /b 1
