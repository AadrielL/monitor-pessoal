$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$PythonExe = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
$BackendDir = Join-Path $RepoRoot "backend"
$TaskName = "MonitorPessoalServidor"

if (-not (Test-Path $PythonExe)) {
    throw "Virtualenv não encontrado em $PythonExe"
}

$Action = New-ScheduledTaskAction `
    -Execute $PythonExe `
    -Argument "-m uvicorn app.main:app --host 0.0.0.0 --port 8765" `
    -WorkingDirectory $BackendDir

$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
Write-Host "Tarefa '$TaskName' registrada para iniciar automaticamente ao entrar no Windows." -ForegroundColor Green
