#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT_DIR"

echo "===================================================================="
echo "  Monitor Pessoal - Verificar e Atualizar Servidor WSL2"
echo "===================================================================="

if command -v python3 >/dev/null 2>&1; then
  python3 scripts/check_updates.py || true
fi

echo ""
echo "[1/2] Buscando atualizações no GitHub (origin/main)..."
git fetch --tags origin
git pull --ff-only origin main

echo ""
echo "[2/2] Subindo container atualizado no Ubuntu WSL2..."
bash scripts/subir-wsl.sh
