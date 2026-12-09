@echo off
title SPIDEY - Voice clone install
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup\install_voice.ps1"
pause
