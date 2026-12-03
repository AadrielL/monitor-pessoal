#!/usr/bin/env bash
set -euo pipefail

echo "=== Configurando VPS Hostinger (Tailscale + Caddy HTTPS) ==="

if ! command -v tailscale >/dev/null 2>&1; then
  echo "[1/3] Instalando Tailscale..."
  curl -fsSL https://tailscale.com/install.sh | sh
else
  echo "[1/3] Tailscale já instalado."
fi

if ! command -v caddy >/dev/null 2>&1; then
  echo "[2/3] Instalando Caddy..."
  sudo apt-get update
  sudo apt-get install -y debian-keyring debian-archive-keyring apt-transport-https curl
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
  sudo apt-get update
  sudo apt-get install -y caddy
else
  echo "[2/3] Caddy já instalado."
fi

echo "[3/3] Aplicando Caddyfile..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
sudo cp "${SCRIPT_DIR}/Caddyfile" /etc/caddy/Caddyfile
sudo systemctl enable caddy
sudo systemctl restart caddy

echo ""
echo "Proximos passos na VPS:"
echo "1. Execute: sudo tailscale up"
echo "2. Edite /etc/caddy/Caddyfile trocando dominio e IP Tailscale (100.x.y.z) do seu PC."
echo "3. Recarregue: sudo systemctl reload caddy"
