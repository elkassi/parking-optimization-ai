@echo off
setlocal
cd /d "%~dp0"
set "DVC_NO_ANALYTICS=1"
set "DVC_NO_UPDATE_CHECK=1"
set "PYTHONUTF8=1"
set "PY=.tools\dvc\Scripts\python.exe"
set "DVC=.tools\dvc\Scripts\dvc.exe"
git rev-parse --is-inside-work-tree >nul 2>&1
if errorlevel 1 (
    echo Ouvrez une copie du projet obtenue avec git clone sur la branche integration-v3.
    goto failed
)
if exist "%PY%" goto dependencies
echo Preparation de l'environnement DVC local...
py -3.13 -V >nul 2>&1
if not errorlevel 1 (
    py -3.13 -m venv ".tools\dvc"
) else (
    where py >nul 2>&1
    if errorlevel 1 (
        python -m venv ".tools\dvc"
    ) else (
        py -3 -m venv ".tools\dvc"
    )
)
if errorlevel 1 goto failed
:dependencies
if not exist "%DVC%" goto install
"%PY%" -c "from importlib.metadata import version; import gerer_donnees; assert version('dvc') == '3.67.1'" >nul 2>&1
if not errorlevel 1 goto pull
:install
echo Installation de DVC et des outils de lecture des plans...
"%PY%" -m ensurepip --upgrade
if errorlevel 1 goto failed
"%PY%" -m pip install --disable-pip-version-check -r requirements-dvc.txt
if errorlevel 1 goto failed
:pull
echo Recuperation du garage synthetique depuis le depot DVC de l'equipe...
"%DVC%" pull -r equipe donnees/garage.json.dvc
if errorlevel 1 goto failed
"%PY%" gerer_donnees.py indexer
if errorlevel 1 goto failed
echo Le garage est pret. Lancez Demarrer.bat pour essayer une analyse.
if /I not "%~1"=="--sans-pause" pause
exit /b 0
:failed
echo Synchronisation interrompue. Verifiez Git, Python 3.13 et la connexion Internet.
if /I not "%~1"=="--sans-pause" pause
exit /b 1
