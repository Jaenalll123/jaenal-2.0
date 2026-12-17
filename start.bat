@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1

set "PY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" set "PY=python"

if not exist "data\demo.db" (
  if not exist "data\mydata.db" (
    echo Menyiapkan data demo...
    "%PY%" make_demo.py
  )
)

"%PY%" app.py
if errorlevel 1 pause
