@echo off
setlocal
set "ROOT=%~dp0"
set "PYTHONPATH=%ROOT%app"
set PYTHONNOUSERSITE=1
set PYTHONHOME=
start "" "%ROOT%python\pythonw.exe" -m pvtrad.gui %*
