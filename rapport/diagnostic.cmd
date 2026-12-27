@echo off
setlocal
pushd "%~dp0"
echo ==== Parkform - diagnostic sans installation ====
set "absent=0"
for %%p in (git pdflatex) do (
  where %%p >nul 2>&1
  if errorlevel 1 (
    echo [MANQUE] %%p
    set "absent=1"
  ) else (
    echo [OK] %%p
  )
)
for %%p in (code antigravity python java) do (
  where %%p >nul 2>&1
  if errorlevel 1 (echo [FACULTATIF] %%p non trouve dans PATH) else (echo [OK] %%p)
)
if exist main.tex (echo [OK] main.tex) else (
  echo [MANQUE] main.tex
  set "absent=1"
)
for %%s in (diagrammes\*.puml) do (
  if not exist "diagrammes\pdf\%%~ns.pdf" (
    echo [MANQUE] diagrammes\pdf\%%~ns.pdf
    set "absent=1"
  )
)
if "%absent%"=="0" echo Lancer compiler.cmd pour valider les paquets et les renvois.
if "%absent%"=="1" echo Lire README.md avant de compiler.
popd
exit /b %absent%
