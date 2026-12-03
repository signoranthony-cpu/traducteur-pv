@echo off
setlocal
set "ROOT=%~dp0"
set "PYTHONPATH=%ROOT%app"
set PYTHONNOUSERSITE=1
set PYTHONHOME=
rem Cache Python de l'application vide a chaque lancement : une mise a jour copiee
rem par-dessus l'ancienne version est toujours prise en compte.
if exist "%ROOT%app\pvtrad\__pycache__" rd /s /q "%ROOT%app\pvtrad\__pycache__" 2>nul
start "" "%ROOT%python\pythonw.exe" -m pvtrad.gui %*
