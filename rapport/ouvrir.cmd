@echo off
setlocal
pushd "%~dp0"
where code >nul 2>nul
if errorlevel 1 (
  echo Ouvrez ce dossier dans VS Code puis main.tex.
  pause
  popd
  exit /b 1
)
if not exist main.pdf (
  call compiler.cmd
  if errorlevel 1 (
    popd
    exit /b 1
  )
)
echo Dans main.tex, utilisez Ctrl+Alt+V pour le PDF a droite.
call code --new-window "%CD%" "%CD%\main.tex"
popd
