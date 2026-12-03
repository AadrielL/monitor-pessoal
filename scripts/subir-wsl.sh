#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT_DIR"

if ! docker info >/dev/null 2>&1; then
  echo "[ERRO] O servico Docker nao esta ativo no Ubuntu WSL2."
  echo "Execute: sudo systemctl start docker"
  exit 1
fi

if [ -z "${DOCKER_OLLAMA_URL:-}" ]; then
  if curl -fsS --max-time 1 "http://127.0.0.1:11434/api/tags" >/dev/null 2>&1; then
    export DOCKER_OLLAMA_URL="http://127.0.0.1:11434"
  else
    WIN_IP="$(ip route show default 2>/dev/null | awk '{print $3; exit}')"
    if [ -n "${WIN_IP:-}" ] && curl -fsS --max-time 1 "http://${WIN_IP}:11434/api/tags" >/dev/null 2>&1; then
      export DOCKER_OLLAMA_URL="http://${WIN_IP}:11434"
    else
      export DOCKER_OLLAMA_URL="http://127.0.0.1:11434"
    fi
  fi
fi

echo "===================================================================="
echo "  Monitor Pessoal - Modo Leve no WSL2 (sem Docker Desktop)"
echo "  Pasta:  $ROOT_DIR"
echo "  Ollama: $DOCKER_OLLAMA_URL"
echo "===================================================================="

docker compose -f docker-compose.yml -f docker-compose.wsl.yml up -d --no-deps --build --force-recreate backend

OK=0
for _ in $(seq 1 20); do
  if curl -fsS http://127.0.0.1:8765/health 2>/dev/null | grep -q '"ok":true'; then
    OK=1
    break
  fi
  sleep 1
done

if [ "$OK" -eq 1 ]; then
  echo "[OK] monitor-backend ativo em http://127.0.0.1:8765"
  curl -fsS http://127.0.0.1:8765/health && echo ""
else
  echo "[AVISO] O container iniciou, mas /health nao respondeu em 20s. Verifique os logs:"
  docker logs --tail 30 monitor-backend || true
  exit 1
fi

if curl -fsS --max-time 2 "${DOCKER_OLLAMA_URL}/api/tags" >/dev/null 2>&1; then
  echo "[OK] Ollama acessivel em ${DOCKER_OLLAMA_URL}"
else
  echo "[INFO] Ollama nao respondeu em ${DOCKER_OLLAMA_URL}."
  echo "       Abra o Ollama no Windows e libere o acesso do WSL2 (veja docs/guias/DOCKER.md)."
fi
