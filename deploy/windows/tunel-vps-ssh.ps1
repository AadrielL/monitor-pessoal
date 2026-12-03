param(
    [Parameter(Mandatory = $true)]
    [string]$VpsHost,
    [string]$VpsUser = "root",
    [int]$VpsPort = 22,
    [int]$RemotePort = 8765,
    [int]$LocalPort = 8765
)

Write-Host "Iniciando túnel SSH reverso para ${VpsUser}@${VpsHost}:${VpsPort}..." -ForegroundColor Cyan
Write-Host "Pressione Ctrl+C para encerrar." -ForegroundColor DarkGray

while ($true) {
    try {
        ssh -N -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes `
            -p $VpsPort -R "127.0.0.1:${RemotePort}:127.0.0.1:${LocalPort}" "${VpsUser}@${VpsHost}"
    } catch {
        Write-Host "Conexão encerrada: $_" -ForegroundColor Yellow
    }
    Write-Host "Reconectando em 5 segundos..." -ForegroundColor Yellow
    Start-Sleep -Seconds 5
}
