$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

Set-Location $RepoRoot
git config core.hooksPath .githooks

$HookFile = Join-Path $RepoRoot ".githooks\commit-msg"
if (Test-Path $HookFile) {
    $Content = [System.IO.File]::ReadAllText($HookFile) -replace "`r`n", "`n"
    [System.IO.File]::WriteAllText($HookFile, $Content, (New-Object System.Text.UTF8Encoding $false))
}

Write-Host "Hooks Git configurados em .githooks (core.hooksPath = .githooks)." -ForegroundColor Green
Write-Host "Valide seus commits usando: .\scripts\auto-commit.ps1" -ForegroundColor Cyan
