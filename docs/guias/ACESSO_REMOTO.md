# Guia de Acesso Remoto (PC como Servidor Fora de Casa)

Para acessar seus agentes de qualquer lugar no 4G/5G (no Redmi e no Moto E7) sem abrir portas perigosas no roteador de casa, você tem **duas opções excelentes**.

---

## Opção 1 — Hostinger VPS + Tailscale + Caddy HTTPS (Recomendado)

**Por que é a melhor escolha para você:**
- A VPS na Hostinger fica 24h online com IP público e HTTPS automático via Caddy.
- O Moto E7 e o Redmi **não precisam rodar VPN** em segundo plano (economiza bateria e memória RAM).
- A captura nativa de notificações do WhatsApp continua enviando tudo para o seu PC mesmo no 4G!

### Passo a Passo

1. **No seu PC Windows:**
   - Instale o [Tailscale para Windows](https://tailscale.com/download/windows) e entre na sua conta.
   - Anote o IP `100.X.Y.Z` do seu PC no painel do Tailscale.
   - *(Opcional)* Execute `.\deploy\windows\instalar-inicializacao.ps1` para iniciar o servidor ao ligar o Windows.

2. **Na sua VPS Hostinger (Ubuntu/Debian):**
   - Copie os arquivos da pasta `deploy/vps/` para a VPS e execute:
     ```bash
     chmod +x setup-vps.sh
     ./setup-vps.sh
     sudo tailscale up
     ```
   - Edite `/etc/caddy/Caddyfile` colocando o seu subdomínio (ex.: `monitor.seudominio.com.br`) apontado para o IP da VPS no DNS, e o IP `100.X.Y.Z` do PC:
     ```caddyfile
     monitor.seudominio.com.br {
         encode zstd gzip
         reverse_proxy http://100.X.Y.Z:8765
     }
     ```
   - Recarregue o Caddy: `sudo systemctl reload caddy`.

3. **No Aplicativo Flutter:**
   - Informe `https://monitor.seudominio.com.br` como URL do Servidor.

> **Alternativa sem Tailscale na VPS:** use `.\deploy\windows\tunel-vps-ssh.ps1 -VpsHost <IP_DA_VPS>` no PC Windows e aponte o `Caddyfile` para `http://127.0.0.1:8765`.

---

## Opção 2 — Tailscale Direto (Sem Configurar Domínio na VPS)

1. Instale o Tailscale no **PC Windows** e nos **celulares** (Redmi / Moto E7) com a mesma conta.
2. No app Flutter, informe `http://<IP_TAILSCALE_DO_PC>:8765`.
3. Funciona sem domínio, porém o app do Tailscale precisa permanecer ligado no celular quando estiver fora de casa.
