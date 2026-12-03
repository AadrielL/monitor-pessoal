# Registro Histórico de Mudanças

Este arquivo mantém o histórico detalhado de **o quê foi alterado**, **por quê foi feito**, **como foi implementado** e quais arquivos foram impactados.  
Atualizado automaticamente pela esteira [`scripts/auto_commit.py`](../../scripts/auto_commit.py).

---

## [2026-12-02 23:09] `v0.1.0` — `chore(governanca): inicializar padrao de versionamento, documentacao e esteira de commits`

- **Por quê:** Estabelecer regras claras de SemVer, ADRs, historico rastreavel e automacao de commits antes de escrever codigo
- **Como foi feito:** Criados VERSION, CHANGELOG, estrutura docs/ com templates e ADRs, hook .githooks/commit-msg e scripts auto_commit.py/ps1
- **Impacto / Verificação:** 6 arquivo(s) | checagens puladas (--skip-checks)
- **Arquivos (5):**
  - `.githooks/`
  - `.gitignore`
  - `VERSION`
  - `docs/`
  - `scripts/`

---

## [2026-12-02 23:10] `v0.1.0` — `feat(backend): estruturar nucleo FastAPI, SQLite WAL e autenticacao dupla`

- **Por quê:** Criar base segura e leve em Python 3.11 com persistencia SQLite e suporte simultaneo a Bearer Token (Flutter) e Cookie
- **Como foi feito:** Implementados version.py, config.py com overrides dinamicos, db.py em WAL com schema e seed, e security.py com PBKDF2 e HMAC
- **Impacto / Verificação:** 8 arquivo(s) | checagens puladas (--skip-checks)
- **Arquivos (8):**
  - `backend/.env.example`
  - `backend/app/__init__.py`
  - `backend/app/config.py`
  - `backend/app/db.py`
  - `backend/app/security.py`
  - `backend/app/version.py`
  - `backend/requirements.txt`
  - `scripts/auto_commit.py`

---

## [2026-12-02 23:11] `v0.1.0` — `feat(backend): adicionar roteador de IA hibrida e servicos IMAP, CSV/XLSX/OFX e RSS`

- **Por quê:** Conectar provedores Ollama e Gemini com privacidade e suportar leitura de emails, planilhas/extratos e feeds
- **Como foi feito:** Implementados HybridAIRouter, cliente IMAP com parser financeiro BR, importadores CSV/XLSX/OFX com deduplicacao e coletor RSS/Atom/web_watch
- **Impacto / Verificação:** 6 arquivo(s) | checagens puladas (--skip-checks)
- **Arquivos (6):**
  - `backend/app/ai/__init__.py`
  - `backend/app/ai/router.py`
  - `backend/app/services/__init__.py`
  - `backend/app/services/email_imap.py`
  - `backend/app/services/feeds.py`
  - `backend/app/services/importers.py`

---

## [2026-12-02 23:14] `v0.1.0` — `feat(backend): implementar 6 agentes, orquestrador IA e API REST completa`

- **Por quê:** Orquestrar triagem de emails, WhatsApp, saude financeira, agenda e interesses com endpoints seguros para o app Flutter
- **Como foi feito:** Criados BaseAgent, EmailAgent, WhatsAppAgent, FinanceAgent, TasksCalendarAgent, InterestsAgent, OrchestratorAgent e rotas FastAPI
- **Impacto / Verificação:** 17 arquivo(s) | checagens puladas (--skip-checks)
- **Arquivos (17):**
  - `backend/app/agents/__init__.py`
  - `backend/app/agents/base.py`
  - `backend/app/agents/email_agent.py`
  - `backend/app/agents/finance_agent.py`
  - `backend/app/agents/interests_agent.py`
  - `backend/app/agents/orchestrator.py`
  - `backend/app/agents/tasks_agent.py`
  - `backend/app/agents/whatsapp_agent.py`
  - `backend/app/main.py`
  - `backend/app/routers/__init__.py`
  - `backend/app/routers/agenda.py`
  - `backend/app/routers/agents.py`
  - `backend/app/routers/auth.py`
  - `backend/app/routers/dashboard.py`
  - `backend/app/routers/finance.py`
  - `backend/app/routers/inbox.py`
  - `backend/app/routers/interests.py`

---

## [2026-12-02 23:16] `v0.1.0` — `test(backend): adicionar suite automatizada de importadores, agentes e API`

- **Por quê:** Garantir confiabilidade de ingestao WhatsApp, importacao CSV/XLSX/OFX, calculo de score e roteamento IA
- **Como foi feito:** Criados conftest.py, test_importers.py e test_api.py com SQLite isolado em tmp_path e mocks de IMAP/HTTP/IA
- **Impacto / Verificação:** 3 arquivo(s) | pytest backend passou (14 passed, 1 warning in 4.13s)
- **Arquivos (3):**
  - `backend/tests/conftest.py`
  - `backend/tests/test_api.py`
  - `backend/tests/test_importers.py`

---
