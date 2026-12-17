@echo off
title Stop AspectIQ Background Server
echo Stopping AspectIQ background server (ports 8000 and 5173)...
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8000,5173 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue; Write-Host 'Stopped PID' $_ }"
echo Done.
timeout /t 2 >nul
