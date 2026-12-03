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
