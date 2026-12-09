@echo off
title SPIDEY - debug (sab log yahan dikhega)
cd /d "%~dp0"
set SPIDEY_CONSOLE=1
".venv\Scripts\python.exe" "%~dp0spidey\main.py"
pause
