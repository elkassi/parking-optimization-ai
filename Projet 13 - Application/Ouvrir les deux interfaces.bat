@echo off
setlocal
cd /d "%~dp0" || exit /b 1
rem Preparer le meme environnement une seule fois avant d'ouvrir les deux serveurs.
call "Demarrer.bat" --avec-parkform
exit /b %errorlevel%
