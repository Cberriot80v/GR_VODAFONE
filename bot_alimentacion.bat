@echo off
setlocal
title GR_VODAFONE - Bot de alimentacion
REM ==========================================================================
REM  Bot de alimentacion del dashboard GR_VODAFONE
REM  Vigila D:\GR_VODAFONE y sube al almacenamiento de produccion los Excel
REM  nuevos o modificados. Doble clic para arrancar. Ctrl+C para parar.
REM
REM  Opciones:  bot_alimentacion.bat            -> vigila en bucle (cada 5 min)
REM             bot_alimentacion.bat simular    -> valida sin subir nada
REM             bot_alimentacion.bat una-vez    -> un solo ciclo
REM ==========================================================================
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] No se encuentra Python. Instala Python 3.11+ y marca "Add python.exe to PATH".
  pause & exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/2] Creando entorno virtual por primera vez...
  python -m venv .venv || (echo [ERROR] No se pudo crear el entorno virtual & pause & exit /b 1)
  echo [2/2] Instalando dependencias...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo [ERROR] Fallo instalando dependencias & pause & exit /b 1)
)

if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo [AVISO] Se ha creado el archivo .env. Rellena S3_BUCKET, S3_ENDPOINT_URL,
  echo         AWS_ACCESS_KEY_ID y AWS_SECRET_ACCESS_KEY y vuelve a ejecutar.
  notepad ".env"
  pause & exit /b 1
)

if /i "%~1"=="simular" (
  ".venv\Scripts\python.exe" scripts\bot_alimentacion.py --simular
  pause & exit /b %errorlevel%
)
if /i "%~1"=="una-vez" (
  ".venv\Scripts\python.exe" scripts\bot_alimentacion.py --una-vez
  exit /b %errorlevel%
)

echo Bot en marcha. Registro: logs\bot.log y logs\bot_envios.csv. Ctrl+C para detener.
".venv\Scripts\python.exe" scripts\bot_alimentacion.py
pause
