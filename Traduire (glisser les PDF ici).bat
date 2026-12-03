@echo off
setlocal
chcp 65001 >nul
title Traducteur PV - mode console
set "ROOT=%~dp0"
set "PYTHONPATH=%ROOT%app"
set PYTHONNOUSERSITE=1
set PYTHONHOME=
set PYTHONUTF8=1
if "%~1"=="" (
  echo Glissez un ou plusieurs fichiers PDF sur ce fichier .bat.
  pause
  exit /b
)
"%ROOT%python\python.exe" -m pvtrad.cli %*
echo.
pause
