@echo off
setlocal
cd /d "%~dp0\..\frontend"
chcp 65001 >nul
call npm ci
if errorlevel 1 goto end
call npm run build
:end
pause
