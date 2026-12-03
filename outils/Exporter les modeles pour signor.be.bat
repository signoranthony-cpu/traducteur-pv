@echo off
setlocal
chcp 65001 >nul
title Traducteur PV - export des modeles pour le serveur
rem A lancer sur un PC ou les modeles sont deja installes.
rem Cree le dossier "export-modeles" a cote de "Traducteur PV.bat", avec :
rem   - opusmt-fr-nl-ct2-int8.zip et opusmt-nl-fr-ct2-int8.zip  -> a deposer sur signor.be/traducteur-pv/modeles/
rem   - modeles_signor.json (empreintes SHA-256)                  -> a mettre dans le depot (app/pvtrad/)
set "ROOT=%~dp0.."
set "PYTHONPATH=%ROOT%\app"
set PYTHONNOUSERSITE=1
set PYTHONHOME=
set PYTHONUTF8=1
"%ROOT%\python\python.exe" -m pvtrad.models --exporter "%ROOT%\export-modeles"
echo.
pause
