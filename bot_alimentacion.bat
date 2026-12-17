@echo off
setlocal
title GR_VODAFONE - Bot de actualizacion y analisis GTR
REM ==========================================================================
REM  Bot GR_VODAFONE: lee D:\GR_VODAFONE, sube a produccion (si hay bucket),
REM  genera el informe GTR y envia el aviso por email.
REM
REM  bot_alimentacion.bat               -> una ejecucion ahora (solo si hay cambios)
REM  bot_alimentacion.bat forzar        -> informe y aviso aunque no haya cambios
REM  bot_alimentacion.bat probar-email  -> envia un email de prueba
REM  bot_alimentacion.bat simular       -> valida los Excel sin subir ni avisar
REM  bot_alimentacion.bat extensiones  -> lista lo que el bot ha aprendido
REM  bot_alimentacion.bat nueva-skill "Nombre" -> crea una skill nueva
REM  bot_alimentacion.bat programar     -> lo deja en segundo plano (Programador de tareas)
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
  echo [2/2] Instalando librerias...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo [ERROR] Fallo instalando librerias & pause & exit /b 1)
)
if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo [AVISO] Se ha creado .env. Rellena los datos de correo (SMTP_* y ALERTA_EMAIL_PARA),
  echo         guarda y vuelve a ejecutar.
  notepad ".env"
  pause & exit /b 1
)

set PY=".venv\Scripts\python.exe" scripts\bot_alimentacion.py
if /i "%~1"=="forzar"       ( %PY% --forzar        & pause & exit /b )
if /i "%~1"=="probar-email" ( %PY% --probar-email  & pause & exit /b )
if /i "%~1"=="simular"      ( %PY% --simular       & pause & exit /b )
if /i "%~1"=="bucle"        ( %PY% --bucle         & pause & exit /b )
if /i "%~1"=="extensiones"  ( %PY% --extensiones   & pause & exit /b )
if /i "%~1"=="nueva-skill"  ( %PY% --nueva-skill "%~2" & pause & exit /b )
if /i "%~1"=="programar"    ( call scripts\instalar_bot_windows.bat & exit /b )

%PY%
pause
