@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
set "PYTHONUTF8=1"
if not defined P13_API_KEY set "P13_LOCAL_DEMO=1"
set "MLFLOW_TRACKING_URI=sqlite:///mlflow.db"
set "P13_MLFLOW_UI=http://127.0.0.1:5002"
set "MLFLOW_DISABLE_TELEMETRY=true"
set "MLFLOW_DISABLE_AGENT_HINT=1"
call "Demarrer.bat" --installer-v3
if errorlevel 1 exit /b 1
if not exist "donnees\garage.json" call "Synchroniser DVC.bat" --sans-pause
if not exist "donnees\garage.json" goto failed
"%PY%" gerer_donnees.py indexer
if errorlevel 1 goto failed
if /i "%~1"=="--recalculer" goto measure
if not exist "resultats\comparaison_v2_vs_ameliore_plan_vision.json" goto measure
if not exist "resultats\comparaison_v2_vs_ameliore_01_plan_test_m.json" goto measure
if not exist "resultats\comparaison_ortools.csv" goto measure
if not exist "resultats\evaluation_vision_modes.csv" goto measure
if not exist "mlflow.db" goto track
goto services
:measure
echo Calcul des comparaisons de reference. Cette etape peut prendre quelques minutes.
"%PY%" comparer_ortools.py --compare-v2 --plan exemples/plan_vision.dxf --vision
if errorlevel 1 goto failed
"%PY%" comparer_ortools.py --compare-v2
if errorlevel 1 goto failed
"%PY%" evaluer_vision.py
if errorlevel 1 goto failed
:track
"%PY%" suivi_mlflow.py
if errorlevel 1 goto failed
:services
echo MLflow sur %P13_MLFLOW_UI% et API sur http://127.0.0.1:8514/docs
curl.exe --max-time 2 --fail --silent "%P13_MLFLOW_UI%/health" >nul 2>nul
if errorlevel 1 start "Projet 13 - MLflow" /min "%PY%" -m mlflow server --backend-store-uri sqlite:///mlflow.db --host 127.0.0.1 --port 5002 --workers 1
curl.exe --max-time 2 --fail --silent "http://127.0.0.1:8514/sante" >nul 2>nul
if errorlevel 1 start "Projet 13 - API" /min "%PY%" -m uvicorn parking_api:app --no-proxy-headers --host 127.0.0.1 --port 8514
call "Demarrer.bat"
exit /b %errorlevel%
:failed
echo Preparation V3 interrompue. Verifiez le message ci-dessus. Demarrer.bat reste disponible pour ouvrir l'application seule.
pause
exit /b 1
