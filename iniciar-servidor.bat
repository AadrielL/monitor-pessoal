@echo off
chcp 65001 >nul
setlocal

set "ROOT_DIR=%~dp0"
set "VENV_PY=%ROOT_DIR%backend\.venv\Scripts\python.exe"

if not exist "%VENV_PY%" (
    echo [ERRO] Ambiente virtual nao encontrado em "%VENV_PY%".
    echo Rode: py -3.11 -m venv "%ROOT_DIR%backend\.venv" e instale backend\requirements.txt
    pause
    exit /b 1
)

for /f "usebackq delims=" %%I in (`powershell -NoProfile -Command "$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -notmatch 'Loopback|vEthernet|WSL|Tailscale' -and $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -ne '127.0.0.1' } | Select-Object -First 1 -ExpandProperty IPAddress); if (-not $ip) { $ip = '127.0.0.1' }; Write-Output $ip"`) do set "LOCAL_IP=%%I"

echo ====================================================================
echo   Monitor Pessoal Multi-Agente - Servidor Local do PC
echo ====================================================================
echo   Wi-Fi de casa (use no App Flutter): http://%LOCAL_IP%:8765
echo   Localhost neste PC:                 http://127.0.0.1:8765
echo   Docs da API:                        http://127.0.0.1:8765/docs
echo ====================================================================
echo.

cd /d "%ROOT_DIR%backend"
"%VENV_PY%" -m uvicorn app.main:app --host 0.0.0.0 --port 8765
