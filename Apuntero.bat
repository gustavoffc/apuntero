@echo off
rem Abre Apuntero. La primera vez instala lo necesario en esta misma carpeta.
cd /d "%~dp0"
if not exist .venv\Scripts\apuntero.exe (
  echo Preparando Apuntero por primera vez. Puede tardar unos minutos...
  if not exist .venv\Scripts\python.exe py -3 -m venv .venv || python -m venv .venv || goto :sinpython
  .venv\Scripts\python -m pip install --quiet --disable-pip-version-check -e . || goto :error
)
.venv\Scripts\python -m apuntero %*
if errorlevel 1 goto :error
exit /b 0
:sinpython
echo Falta Python 3.11 o mas nuevo. Se descarga gratis de https://www.python.org/downloads/
:error
pause
exit /b 1
