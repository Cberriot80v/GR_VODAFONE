@echo off
REM Programa el bot en segundo plano (Programador de tareas). Ejecutar una sola vez.
cd /d "%~dp0\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\instalar_bot_windows.ps1"
pause
