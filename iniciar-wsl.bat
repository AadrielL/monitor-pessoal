@echo off
chcp 65001 >nul
setlocal

echo ====================================================================
echo   Monitor Pessoal - Subindo no Docker nativo do Ubuntu WSL2
echo ====================================================================
wsl -d Ubuntu bash "/mnt/c/meus projetos/monitor-pessoal/scripts/subir-wsl.sh"
if errorlevel 1 (
    echo.
    echo [ERRO] Nao foi possivel iniciar o container no Ubuntu WSL2.
)
echo.
pause
