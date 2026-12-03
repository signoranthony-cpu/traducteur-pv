@echo off
setlocal
chcp 65001 >nul
title Traducteur PV - installation des modeles
set "ROOT=%~dp0"
set "PYTHONPATH=%ROOT%app"
set PYTHONNOUSERSITE=1
set PYTHONHOME=
set PYTHONUTF8=1
"%ROOT%python\python.exe" -m pvtrad.models
echo.
pause
