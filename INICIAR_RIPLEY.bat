@echo off
setlocal
cd /d "%~dp0"
title RIPLEY - Laboratorio 10
where python >nul 2>nul
if errorlevel 1 (
 echo No se encontro Python. Instale Python 3.11+ y vuelva a iniciar.
 pause
 exit /b 1
)
python -m pip install -r requirements.txt
if errorlevel 1 (
 echo No se pudieron instalar las dependencias de Python.
 pause
 exit /b 1
)
python iniciar.py
if errorlevel 1 pause
