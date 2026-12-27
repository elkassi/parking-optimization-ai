@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
if not defined P13_API_KEY set "P13_LOCAL_DEMO=1"
set "PARKFORM_PY=.venv\Scripts\python.exe"
set "URL=http://127.0.0.1:8517"
set "RETRY="
if /i "%~1"=="--attendre" set "RETRY=--retry-connrefused --retry 60 --retry-delay 1 --retry-max-time 60"

rem Reutiliser le serveur local si le studio est deja disponible.
curl.exe -q --noproxy "*" --max-time 3 --fail --silent %RETRY% "%URL%/studio/index.html" | findstr /i /l /c:"studio.js" >nul
if not errorlevel 1 (
    start "" "%URL%/"
    exit /b 0
)
if defined RETRY exit /b 1

if not exist "studio\index.html" goto interface
if not exist "studio\studio.js" goto interface
if exist "%PARKFORM_PY%" goto dependencies
echo Preparation de Python pour Parkform...
where.exe py >nul 2>nul
if errorlevel 1 (
    python -m venv .venv
) else (
    py -3.13 --version >nul 2>nul
    if errorlevel 1 (py -3 -m venv .venv) else (py -3.13 -m venv .venv)
)
if errorlevel 1 goto failed

:dependencies
"%PARKFORM_PY%" -c "import sys; sys.exit(sys.version_info < (3, 12))"
if errorlevel 1 goto python_version
"%PARKFORM_PY%" -c "from importlib.util import find_spec; from importlib.metadata import version; import sys; sys.exit(not all(find_spec(m) for m in 'ezdxf cv2 shapely ortools reportlab fastapi uvicorn python_multipart yaml pydantic plotly sklearn joblib'.split()) or version('scikit-learn') != '1.10.0')" >nul 2>nul
if not errorlevel 1 goto run
echo Installation des dependances dans .venv...
"%PARKFORM_PY%" -m ensurepip --upgrade
if errorlevel 1 goto failed
"%PARKFORM_PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed

:run
echo Parkform s'ouvre sur %URL%/
echo Gardez cette fenetre ouverte. Pour arreter le serveur, appuyez sur Ctrl+C.
rem Seule l'ouverture du navigateur est en arriere-plan.
start "" /b "%ComSpec%" /d /c call "%~nx0" --attendre
"%PARKFORM_PY%" -m uvicorn studio_api:app --no-proxy-headers --host 127.0.0.1 --port 8517
if errorlevel 1 goto failed
exit /b 0

:interface
echo Interface incomplete. Verifiez le dossier studio et consultez PARKFORM.md.
pause
exit /b 1

:python_version
echo Python 3.12 minimum requis pour le modele. Installez Python 3.13,
echo renommez le dossier .venv existant, puis relancez ce fichier.
pause
exit /b 1

:failed
echo Demarrage interrompu. Verifiez Python, le port 8517 et le message ci-dessus.
pause
exit /b 1
