param(
    [int]$DebounceSeconds = 5,
    [switch]$AutoCheckpoint,
    [string]$CheckpointBranch = "wip/auto-checkpoints"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

Write-Host "Observando alterações em: $RepoRoot" -ForegroundColor Cyan
if ($AutoCheckpoint) {
    Write-Host "Modo checkpoint automático ATIVO na branch '$CheckpointBranch'." -ForegroundColor Yellow
} else {
    Write-Host "Modo alerta ativo (mostra arquivos alterados e comando pronto da esteira). Ctrl+C para sair." -ForegroundColor Green
}

$Watcher = New-Object System.IO.FileSystemWatcher
$Watcher.Path = $RepoRoot
$Watcher.IncludeSubdirectories = $true
$Watcher.EnableRaisingEvents = $true

$IgnoreRegex = '\\(\.git|\.venv|__pycache__|build|\.dart_tool|\.gradle|\.pytest_cache)\\|backend\\data\\|CHANGELOG\.md$|REGISTRO_MUDANCAS\.md$'
$Pending = [System.Collections.Generic.HashSet[string]]::new()
$LastEvent = Get-Date

$Action = {
    $Rel = $Event.SourceEventArgs.FullPath.Substring($RepoRoot.Length).TrimStart('\')
    if ($Rel -and ($Rel -notmatch $IgnoreRegex)) {
        [void]$Pending.Add($Rel)
        $script:LastEvent = Get-Date
    }
}

$Handlers = @(
    Register-ObjectEvent $Watcher Changed -Action $Action
    Register-ObjectEvent $Watcher Created -Action $Action
    Register-ObjectEvent $Watcher Deleted -Action $Action
    Register-ObjectEvent $Watcher Renamed -Action $Action
)

try {
    while ($true) {
        Start-Sleep -Seconds 1
        if ($Pending.Count -gt 0 -and ((Get-Date) - $LastEvent).TotalSeconds -ge $DebounceSeconds) {
            $Files = @($Pending)
            $Pending.Clear()
            $Count = $Files.Count
            Write-Host "`n[watch] $Count alteração(ões) detectada(s): $($Files[0..([Math]::Min(4, $Count-1))] -join ', ')" -ForegroundColor Cyan

            if ($AutoCheckpoint) {
                $CurrentBranch = (git branch --show-current).Trim()
                if ($CurrentBranch -ne $CheckpointBranch) {
                    $Exists = git branch --list $CheckpointBranch
                    if ($Exists) { git checkout $CheckpointBranch | Out-Null } else { git checkout -b $CheckpointBranch | Out-Null }
                }
                & py -3.11 (Join-Path $PSScriptRoot "auto_commit.py") `
                    --type chore `
                    --summary "registrar checkpoint automatico de desenvolvimento" `
                    --why "Preservar progresso continuo durante sessao de codificacao" `
                    --how ("Alteracoes salvas detectadas em: " + ($Files[0..([Math]::Min(4, $Count-1))] -join ", ")) `
                    --skip-checks
            } else {
                Write-Host "Sugestão: .\scripts\auto-commit.ps1 -Interactive" -ForegroundColor DarkGray
            }
        }
    }
} finally {
    foreach ($h in $Handlers) { Unregister-Event -SubscriptionId $h.SubscriptionId -ErrorAction SilentlyContinue }
    $Watcher.Dispose()
}
