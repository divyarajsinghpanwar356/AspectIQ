@echo off
title AspectIQ - AI Product Review Intelligence
cd /d "%~dp0"

echo Starting AspectIQ in background and opening app window...
powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0launch_app.ps1"
exit /b 0
