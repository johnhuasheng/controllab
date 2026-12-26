@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title ControlLab Setup
set "PYTHONUTF8=1"
if exist "runtime\python.exe" (
  "runtime\python.exe" -s -E "scripts\setup_check.py"
  goto finish
)
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto nopython
%PY% -c "import sys; sys.exit(sys.version_info < (3, 12))"
if errorlevel 1 goto nopython
type "scripts\msg_installing.txt"
echo.
if not exist "backend\.venv\Scripts\python.exe" %PY% -m venv "backend\.venv"
if errorlevel 1 goto failed
"backend\.venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r "backend\requirements.txt"
if errorlevel 1 goto failed
"backend\.venv\Scripts\python.exe" "scripts\setup_check.py"
goto finish
:nopython
type "scripts\msg_no_python.txt"
echo.
goto finish
:failed
type "scripts\msg_failed.txt"
echo.
:finish
if not "%~1"=="/q" pause
