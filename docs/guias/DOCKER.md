# Guia Docker — Subindo Tudo em 1 Comando (PC ou VPS Hostinger)

Com [`docker-compose.yml`](../../docker-compose.yml), todo o servidor do **Monitor Pessoal** sobe em container com persistência automática do banco SQLite (`backend/data/monitor.db`) e dos modelos de IA local.

---

## 1. Tudo em 1 Comando (Back-end + Ollama + Modelo Automático)

Na raiz do projeto (`C:\meus projetos\monitor-pessoal`):

```powershell
docker compose up -d --build
```

Ou simplesmente dê um duplo clique em [`iniciar-docker.bat`](../../iniciar-docker.bat) no Windows *(basta que o Docker Desktop esteja aberto e ativo)*.

**O que sobe automaticamente:**
- **`monitor-backend`** (`FastAPI + Uvicorn` na porta `8765`), lendo suas variáveis de `backend/.env` e gravando o banco em `./backend/data/monitor.db`.
- **`monitor-ollama`** (`ollama/ollama:latest`), com volume persistente `ollama_models`.
- **`monitor-ollama-init`**, que na primeira subida verifica se o modelo definido em `OLLAMA_MODEL` (padrão `qwen2.5:3b`) já está no volume e faz o download automaticamente em segundo plano — sem travar o startup da API.

---

## 2. Modo Leve (Usar Apenas o Container do Back-end)

Se você já tem o **Ollama instalado nativamente no Windows** *(recomendado em PCs com 7,8 GB de RAM para não duplicar o modelo em disco/memória)* ou estiver rodando em uma **VPS pequena com Gemini API + regras locais**:

1. Para usar o Ollama já instalado no seu Windows:
   ```powershell
   $env:DOCKER_OLLAMA_URL="http://host.docker.internal:11434"
   docker compose up -d --no-deps --build backend
   ```
2. Para rodar **sem Ollama** (ex.: VPS pequena usando `AI_MODE=gemini_only` ou `hybrid` com fallback local):
   ```bash
   docker compose up -d --no-deps --build backend
   ```

---

## 2.1. Rodando direto no WSL2 (Sem Docker Desktop e Usando o Ollama do Windows — Mais Leve!)

Se o seu **Ubuntu no WSL2** já tem Docker nativo instalado, essa é a forma **mais leve** no PC (dispensa o Docker Desktop e não sobe um segundo Ollama):

- **Caminho do projeto no WSL2:** `/mnt/c/meus projetos/monitor-pessoal`
- **Comando dentro do Ubuntu WSL2:**
  ```bash
  cd "/mnt/c/meus projetos/monitor-pessoal"
  bash scripts/subir-wsl.sh
  ```
- **Pelo Windows (duplo clique):** execute [`iniciar-wsl.bat`](../../iniciar-wsl.bat).

O script usa [`docker-compose.wsl.yml`](../../docker-compose.wsl.yml), que sobe **apenas** o container `monitor-backend` (~80 MB de RAM), grava o SQLite WAL em volume Linux ext4 nativo (`monitor_data`) para máxima performance e aponta automaticamente para o Ollama do Windows.

### Conectando ao Ollama do Windows e aos Celulares no Wi-Fi (Windows 11)
Como o Ollama roda no Windows (`127.0.0.1:11434`) e os celulares na rede acessam seu IP do Wi-Fi (`192.168.10.100:8765`), você tem duas opções:

1. **Opção mais limpa no Windows 11 (`networkingMode=mirrored`):**
   Crie/edite `C:\Users\morai\.wslconfig`:
   ```ini
   [wsl2]
   networkingMode=mirrored
   ```
   *(Quando puder reiniciar o WSL com `wsl --shutdown`, o WSL passa a compartilhar `127.0.0.1` e o IP do Wi-Fi diretamente com o Windows!)*
2. **Sem reiniciar o WSL:**
   - Defina a variável de ambiente do Windows `OLLAMA_HOST=0.0.0.0:11434` e reinicie o app Ollama (e libere a porta `11434` no Firewall do Windows para a rede WSL).
   - Para encaminhar a porta `8765` do Wi-Fi para o WSL2, execute em PowerShell Administrador:
     ```powershell
     $wslIp = (wsl -d Ubuntu hostname -I).Trim().Split()[0]
     netsh interface portproxy add v4tov4 listenport=8765 listenaddress=0.0.0.0 connectport=8765 connectaddress=$wslIp
     New-NetFirewallRule -DisplayName "Monitor Pessoal 8765" -Direction Inbound -LocalPort 8765 -Protocol TCP -Action Allow
     ```

---

## 3. Rodando 24h Direto na VPS Hostinger (`179.66.138.16`) com Nginx

Se preferir deixar o servidor ligado 24h direto na sua VPS *(sem precisar manter o PC de casa ligado)*:

1. No DNS de `viaamoris.com.br`, garanta o registro tipo **`A`**: `monitor` → `179.66.138.16`.
2. Na VPS, clone/copie o projeto e preencha `backend/.env` (você pode reaproveitar o seu `backend/.env` local).
3. Suba o container:
   - Com Ollama junto: `docker compose up -d --build` *(se a VPS tiver RAM suficiente)*.
   - Modo leve (Gemini + regras locais): `docker compose up -d --no-deps --build backend`.
4. Configure o proxy reverso no **Nginx** usando [`deploy/vps/nginx-monitor.conf`](../../deploy/vps/nginx-monitor.conf):
   ```bash
   sudo cp deploy/vps/nginx-monitor.conf /etc/nginx/sites-available/monitor.viaamoris.com.br
   sudo ln -s /etc/nginx/sites-available/monitor.viaamoris.com.br /etc/nginx/sites-enabled/
   sudo nginx -t && sudo systemctl reload nginx
   sudo certbot --nginx -d monitor.viaamoris.com.br
   ```
5. No aplicativo Flutter, conecte usando `https://monitor.viaamoris.com.br`.

---

## 4. Comandos Úteis do Dia a Dia

- **Ver status dos containers:**
  ```powershell
  docker compose ps
  ```
- **Acompanhar logs em tempo real (API e download inicial do Ollama):**
  ```powershell
  docker compose logs -f backend
  docker compose logs -f ollama-init
  ```
- **Reiniciar após editar `backend/.env`:**
  ```powershell
  docker compose up -d --force-recreate backend
  ```
- **Parar os containers (sem apagar seus dados):**
  ```powershell
  docker compose down
  ```
- **Backup dos dados:** basta copiar o arquivo `backend/data/monitor.db` (todo o histórico do SQLite fica fora do container, montado na pasta `backend/data/`).
