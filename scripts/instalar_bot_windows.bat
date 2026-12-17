@echo off
REM Registra el bot en el Programador de tareas de Windows: se ejecuta cada 10 minutos
REM mientras el usuario tenga la sesión iniciada. Ejecutar una sola vez desde la carpeta del proyecto.
cd /d %~dp0\..
set PROYECTO=%cd%
schtasks /Create /F /SC MINUTE /MO 10 /TN "GR_VODAFONE Bot Alimentacion" ^
  /TR "\"%PROYECTO%\bot_alimentacion.bat\" una-vez"
echo.
echo Tarea creada. Para verla: Programador de tareas ^> "GR_VODAFONE Bot Alimentacion".
echo Para quitarla: schtasks /Delete /TN "GR_VODAFONE Bot Alimentacion" /F
pause
