@echo off
setlocal
cd /d "%~dp0\.."
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PY=runtime\python.exe"
if not exist "%PY%" set "PY=py -3"
if not exist "backend\.venv\Scripts\python.exe" %PY% -m venv "backend\.venv"
if errorlevel 1 goto end
"backend\.venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r "backend\requirements.txt" -r "backend\requirements-dev.txt" uv
if errorlevel 1 goto end
where node >nul 2>nul
if errorlevel 1 (
  echo Node.js 22+ not found. Frontend changes need it: https://nodejs.org/
  goto end
)
cd frontend
call npm ci
:end
if not "%~1"=="/q" pause
