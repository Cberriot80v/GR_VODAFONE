# Registra el bot GR_VODAFONE en el Programador de tareas de Windows.
# - Se ejecuta oculto (pythonw.exe, sin ventana) en segundo plano.
# - Cada dia desde BOT_HORA_INICIO, repitiendo cada BOT_REPETIR_MINUTOS durante 14 horas.
# - Tambien al iniciar sesion.
# - Despierta el equipo si esta suspendido (WakeToRun) y recupera ejecuciones perdidas.
# - No se solapa: si una ejecucion sigue en marcha, la siguiente se ignora.
param(
  [string]$Hora = "",
  [int]$RepetirMinutos = 0
)
$ErrorActionPreference = "Stop"
$Proyecto = Split-Path -Parent $PSScriptRoot
Set-Location $Proyecto

function Leer-Env($nombre, $defecto) {
  if (Test-Path ".env") {
    $l = Get-Content ".env" | Where-Object { $_ -match "^\s*$nombre\s*=" } | Select-Object -First 1
    if ($l) { $v = ($l -split "=", 2)[1].Trim(); if ($v) { return $v } }
  }
  return $defecto
}
if (-not $Hora) { $Hora = Leer-Env "BOT_HORA_INICIO" "08:00" }
if (-not $RepetirMinutos) { $RepetirMinutos = [int](Leer-Env "BOT_REPETIR_MINUTOS" "30") }

$Pythonw = Join-Path $Proyecto ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $Pythonw)) { throw "No existe $Pythonw. Ejecuta antes bot_alimentacion.bat para crear el entorno." }
$Script = Join-Path $Proyecto "scripts\bot_alimentacion.py"

$Accion = New-ScheduledTaskAction -Execute $Pythonw -Argument "`"$Script`"" -WorkingDirectory $Proyecto
$Diario = New-ScheduledTaskTrigger -Daily -At $Hora
$Rep = New-ScheduledTaskTrigger -Once -At $Hora -RepetitionInterval (New-TimeSpan -Minutes $RepetirMinutos) -RepetitionDuration (New-TimeSpan -Hours 14)
$Diario.Repetition = $Rep.Repetition
$Inicio = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$Ajustes = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries `
  -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
$Principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName "GR_VODAFONE Bot" -Action $Accion -Trigger @($Diario, $Inicio) `
  -Settings $Ajustes -Principal $Principal -Description "Actualiza datos GR_VODAFONE, genera informe GTR y avisa por email" -Force | Out-Null

Write-Host ""
Write-Host "Tarea 'GR_VODAFONE Bot' creada:" -ForegroundColor Green
Write-Host "  - Cada dia desde las $Hora, cada $RepetirMinutos minutos durante 14 h, y al iniciar sesion."
Write-Host "  - Oculta, despierta el equipo si esta suspendido y solo avisa cuando hay datos nuevos."
Write-Host "  - Registro: $Proyecto\logs\bot.log"
Write-Host ""
Write-Host "Para que pueda despertar el PC: Opciones de energia > Configuracion avanzada > Suspender > Permitir temporizadores de reactivacion = Habilitar."
Write-Host "Para quitarla: Unregister-ScheduledTask -TaskName 'GR_VODAFONE Bot' -Confirm:`$false"
