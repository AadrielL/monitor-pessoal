@echo off
chcp 65001 >nul
setlocal

set "ROOT_DIR=%~dp0"
cd /d "%ROOT_DIR%"

docker info >nul 2>&1
if errorlevel 1 (
    echo [ERRO] O Docker Desktop nao esta rodando neste PC.
    echo Abra o aplicativo Docker Desktop, aguarde o icone ficar verde e tente novamente.
    pause
    exit /b 1
)

for /f "usebackq delims=" %%I in (`powershell -NoProfile -Command "$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -notmatch 'Loopback|vEthernet|WSL|Tailscale' -and $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -ne '127.0.0.1' } | Select-Object -First 1 -ExpandProperty IPAddress); if (-not $ip) { $ip = '127.0.0.1' }; Write-Output $ip"`) do set "LOCAL_IP=%%I"

echo ====================================================================
echo   Monitor Pessoal Multi-Agente - Iniciando via Docker Compose
echo ====================================================================
docker compose up -d --build
if errorlevel 1 (
    echo.
    echo [ERRO] Falha ao subir os containers Docker.
    pause
    exit /b 1
)

echo.
echo ====================================================================
echo   Containers ativos!
echo   Wi-Fi de casa (use no App Flutter): http://%LOCAL_IP%:8765
echo   Localhost neste PC:                 http://127.0.0.1:8765
echo   Docs da API:                        http://127.0.0.1:8765/docs
echo ====================================================================
docker compose ps
echo.
pause
