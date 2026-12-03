@echo off
setlocal
chcp 65001 >nul
title Traducteur PV - mode console
set "ROOT=%~dp0"
set "PYTHONPATH=%ROOT%app"
set PYTHONNOUSERSITE=1
set PYTHONHOME=
rem Cache Python de l'application vide a chaque lancement : une mise a jour copiee
rem par-dessus l'ancienne version est toujours prise en compte.
if exist "%ROOT%app\pvtrad\__pycache__" rd /s /q "%ROOT%app\pvtrad\__pycache__" 2>nul
set PYTHONUTF8=1
if "%~1"=="" (
  echo Glissez un ou plusieurs fichiers PDF sur ce fichier .bat.
  pause
  exit /b
)
"%ROOT%python\python.exe" -m pvtrad.cli %*
echo.
pause
