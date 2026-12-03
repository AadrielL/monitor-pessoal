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
