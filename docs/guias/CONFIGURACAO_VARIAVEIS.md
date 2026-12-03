# Guia Completo de Configuração das Variáveis de Ambiente (`backend/.env`)

Todas as configurações sensíveis e integrações do servidor ficam no arquivo **`backend/.env`** (criado a partir de [`backend/.env.example`](../../backend/.env.example) e protegido pelo `.gitignore` para nunca vazar no Git).

> **Importante:** O projeto já criou automaticamente um `backend/.env` local na sua máquina com chaves aleatórias para `APP_SECRET_KEY` e `WEBHOOK_TOKEN`. Você só precisa ajustar seu e-mail IMAP, chave do Gemini (opcional) e trocar os PINs padrão.

---

## 1. Tabela de Referência das 19 Variáveis

### Rede e Banco de Dados
| Variável | Obrigatória | Padrão | Para que serve / Onde obter |
| :--- | :--- | :--- | :--- |
| `APP_HOST` | Não | `0.0.0.0` | Aceita conexões da rede local (Wi-Fi dos celulares) e túneis |
| `APP_PORT` | Não | `8765` | Porta HTTP do servidor FastAPI no PC |
| `DATABASE_PATH` | Não | `data/monitor.db` | Caminho do SQLite local (relativo à pasta `backend/`) |
| `PUBLIC_BASE_URL` | Opcional | *(vazio)* | URL pública HTTPS da VPS Hostinger (ex.: `https://monitor.seudominio.com.br`) |

### Segurança, Perfis e Webhook do Celular
| Variável | Obrigatória | Padrão | Para que serve / Onde obter |
| :--- | :--- | :--- | :--- |
| `APP_ACCESS_PIN` | **Sim** | `1234` | PIN inicial do perfil **Adriel Morais** (troque por um PIN pessoal!) |
| `PARTNER_DEFAULT_PIN` | **Sim** | `1234` | PIN inicial do perfil **Ludmylla Teixeira** (troque por um PIN pessoal!) |
| `APP_SECRET_KEY` | **Sim** | *(aleatória)* | Segredo HMAC que assina sessões de login; se alterar, todos precisarão logar de novo |
| `WEBHOOK_TOKEN` | **Sim** | *(aleatória)* | Token secreto usado pelos celulares (WhatsApp + Nubank/Bancos) ao enviar notificações ao PC |

### Motor de IA Híbrida (Ollama Local + Gemini API)
| Variável | Obrigatória | Padrão | Para que serve / Onde obter |
| :--- | :--- | :--- | :--- |
| `AI_MODE` | Não | `hybrid` | `hybrid` (Ollama p/ privado + Gemini p/ geral), `ollama_only` ou `gemini_only` |
| `OLLAMA_BASE_URL` | Não | `http://127.0.0.1:11434` | Endereço local do serviço Ollama rodando no PC |
| `OLLAMA_MODEL` | Não | `qwen2.5:3b` | Modelo local instalado no Ollama (no seu PC: `qwen2.5:3b`, `qwen2.5:1.5b`, `llama3.2:1b`) |
| `GEMINI_API_KEY` | Opcional | *(vazio)* | Chave gratuita do Google AI Studio (`aistudio.google.com/apikey`) |
| `GEMINI_MODEL` | Não | `gemini-2.5-flash` | Modelo Gemini usado para resumos gerais, notícias e transcrição de áudio |
| `ALLOW_GEMINI_FALLBACK_FOR_PRIVATE` | Não | `false` | Se `false`, dados privados (Finanças, WhatsApp, E-mail) **nunca** vão para a nuvem se o Ollama cair |

### E-mail (IMAP SSL) e Agendamento
| Variável | Obrigatória | Padrão | Para que serve / Onde obter |
| :--- | :--- | :--- | :--- |
| `IMAP_HOST` | Para e-mail | `imap.gmail.com` | Servidor IMAP do seu provedor (tabela abaixo) |
| `IMAP_PORT` | Para e-mail | `993` | Porta SSL IMAP padrão (`993`) |
| `IMAP_USER` | Para e-mail | *(vazio)* | Seu endereço completo de e-mail (`seuemail@gmail.com`) |
| `IMAP_PASSWORD` | Para e-mail | *(vazio)* | **Senha de App de 16 dígitos** (não use sua senha normal do Google!) |
| `IMAP_FOLDER` | Não | `INBOX` | Pasta monitorada pelo agente |
| `SYNC_INTERVAL_MINUTES` | Não | `15` | Intervalo em minutos para rodar os agentes em segundo plano (`0` desativa) |

---

## 2. Passo a Passo de Cada Configuração

### A) Definir os PINs do Adriel e da Ludmylla
Você pode definir de dois jeitos:
1. **Antes de iniciar pela primeira vez:** edite `APP_ACCESS_PIN` e `PARTNER_DEFAULT_PIN` no `backend/.env`.
2. **Já dentro do aplicativo Flutter (mais fácil):** entre no perfil (**Adriel** ou **Ludmylla**) e acesse **Mais → Configurações → Trocar PIN de Acesso**.

> **Nota:** Se o banco `backend/data/monitor.db` já existir com `APP_ACCESS_PIN` antigo e você já tiver alterado o PIN pela tela do app, o banco guarda o hash PBKDF2 do novo PIN com segurança.

---

### B) Gerar ou Inspecionar Chaves Fortes (`APP_SECRET_KEY` e `WEBHOOK_TOKEN`)
No seu `backend/.env` local já existem valores fortes gerados na criação do projeto. Se um dia precisar gerar chaves novas pelo PowerShell:

```powershell
& "C:\meus projetos\monitor-pessoal\backend\.venv\Scripts\python.exe" -c "import secrets; print('APP_SECRET_KEY=' + secrets.token_urlsafe(24)); print('WEBHOOK_TOKEN=' + secrets.token_urlsafe(20))"
```

A partir da **`v0.2.2`**, você **não precisa mais copiar o `WEBHOOK_TOKEN` manualmente nos celulares**: ao entrar no app com seu perfil e PIN, o aplicativo busca e salva o token automaticamente do servidor (e você ainda pode consultá-lo ou sobrescrevê-lo em **Mais → Configurações → Notificações Android → WEBHOOK_TOKEN**).

---

### C) Configurar a Chave Gratuita da Gemini API (`GEMINI_API_KEY`)
1. Acesse [Google AI Studio — API Keys](https://aistudio.google.com/apikey) com sua conta Google.
2. Clique em **Create API key** e copie a chave gerada (`AIza...`).
3. Cole em `backend/.env`:
   ```env
   GEMINI_API_KEY=AIzaSy...sua-chave-aqui
   ```

> Mesmo sem preencher a chave, o aplicativo continua 100% funcional usando **Ollama local** e **regras determinísticas**.

---

### D) Confirmar o Ollama Local (`OLLAMA_MODEL`)
Seu PC já possui os modelos `qwen2.5:3b`, `qwen2.5:1.5b` e `llama3.2:1b` baixados:
1. Para conferir os modelos disponíveis no terminal:
   ```powershell
   ollama list
   ```
2. Se o ícone do Ollama não estiver aberto na bandeja do Windows, execute `ollama serve` (ou abra o app Ollama).
3. Como seu PC tem **7,8 GB de RAM**, **`qwen2.5:3b`** é o melhor equilíbrio entre qualidade em português e velocidade. Caso queira ainda menos uso de memória, altere para `OLLAMA_MODEL=qwen2.5:1.5b` (também dá para trocar direto pelo app em *Configurações → Modelo Ollama*).

---

### E) Configurar Leitura de E-mail via IMAP (`IMAP_USER` e `IMAP_PASSWORD`)

#### Gmail (Recomendado)
O Google bloqueia a senha comum da conta em conexões IMAP. Gere uma **Senha de App**:
1. Garanta que a **Verificação em duas etapas (2FA)** está ativada em [myaccount.google.com/security](https://myaccount.google.com/security).
2. No campo de busca da Conta Google (ou dentro de *Verificação em duas etapas*), procure por **Senhas de app** (*App passwords*).
3. Dê um nome como `Monitor Pessoal` e clique em **Criar**.
4. O Google exibirá uma senha de **16 letras** (ex.: `abcd efgh ijkl mnop`). Coloque no `backend/.env` (sem espaços):
   ```env
   IMAP_HOST=imap.gmail.com
   IMAP_PORT=993
   IMAP_USER=seuemail@gmail.com
   IMAP_PASSWORD=abcdefghijklmnop
   ```

#### Outros Provedores
| Provedor | `IMAP_HOST` | `IMAP_PORT` | Observação |
| :--- | :--- | :--- | :--- |
| **Outlook / Hotmail** | `outlook.office365.com` | `993` | Requer senha de app ou IMAP habilitado |
| **Yahoo** | `imap.mail.yahoo.com` | `993` | Gerar senha de app em Segurança da conta |
| **iCloud** | `imap.mail.me.com` | `993` | Gerar senha específica de app em `appleid.apple.com` |

---

### F) Configurar Acesso Remoto (`PUBLIC_BASE_URL`)
Se você configurar a **VPS Hostinger + Caddy + Tailscale** conforme o [Guia de Acesso Remoto](ACESSO_REMOTO.md), informe seu domínio HTTPS em:
```env
PUBLIC_BASE_URL=https://monitor.seudominio.com.br
```
Se estiver usando apenas no Wi-Fi de casa ou via IP direto do Tailscale, pode deixar `PUBLIC_BASE_URL=` em branco.

---

## 3. Como Aplicar e Validar as Alterações

1. Salve o arquivo `backend/.env`.
2. Feche (se estiver aberto) e abra novamente [`iniciar-servidor.bat`](../../iniciar-servidor.bat).
3. No app Flutter (ou no navegador em `http://127.0.0.1:8765/docs`), entre no seu perfil e vá em **Mais → Configurações**:
   - Confira os selos **`Ollama Online`**, **`Gemini Configurado`** e **`IMAP Ativo`**.
   - Na aba **Mensagens → E-mail**, toque no ícone de sincronizar para testar o IMAP na hora.
   - Em **Finanças → ícone de Banco → Simular Nubank**, teste o registro automático no banco.
