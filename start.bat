@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title ControlLab
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE="
if exist "runtime\python.exe" (
  "runtime\python.exe" -s -E "backend\launcher.py" %*
  goto done
)
if exist "backend\.venv\Scripts\python.exe" (
  "backend\.venv\Scripts\python.exe" "backend\launcher.py" %*
  goto done
)
type "scripts\msg_not_installed.txt"
echo.
pause
exit /b 1
:done
if errorlevel 1 pause
