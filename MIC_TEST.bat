@echo off
title SPIDEY - Mic test
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Pehle INSTALL.bat chalao.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "%~dp0spidey\mic_test.py"
echo.
pause
