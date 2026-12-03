@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ====================================================================
echo   Monitor Pessoal - Verificar e Atualizar Servidor (WSL2)
echo ====================================================================
py -3.11 scripts\check_updates.py --apply-wsl
echo.
pause
