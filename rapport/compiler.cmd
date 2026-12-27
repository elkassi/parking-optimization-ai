@echo off
setlocal
pushd "%~dp0"
for %%n in (1 2) do (
  pdflatex -synctex=1 -file-line-error -interaction=nonstopmode -halt-on-error main.tex
  if errorlevel 1 goto erreur
)
echo PDF pret : %CD%\main.pdf
popd
exit /b 0
:erreur
echo Compilation interrompue. Voir main.log.
popd
pause
exit /b 1
