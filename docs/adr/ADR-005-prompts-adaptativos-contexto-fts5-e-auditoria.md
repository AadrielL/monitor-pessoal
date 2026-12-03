# ADR-005 — Paleta Suave em 5 Cores, Prompts Evolutivos com FTS5 e Auditoria de Segurança no Back-end

- **Status:** Aceito (`v0.4.0`)
- **Data:** 2026-12-03
- **Autores:** Adriel Morais & Ludmylla Teixeira + Engenheiro de IA

---

## Contexto

Com o uso contínuo em casal (**Adriel** & **Ludmylla**) e exposição do servidor atrás de proxy/túnel, surgiram três requisitos estruturais:

1. **Identidade visual acolhedora:** harmonizar o aplicativo com as 5 cores suaves preferidas (**Azul, Vermelho/Coral, Verde, Rosa e Branco Pérola**), permitindo transição automática suave ao navegar entre as telas ou escolha fixa em Configurações.
2. **IA que evolui com o contexto sem pesar no hardware:** o system prompt dos agentes e do orquestrador ReAct precisa aprender características de cada perfil ao longo do tempo e recuperar histórico relevante com baixa latência.
3. **Visibilidade e defesa contra invasões:** todo tratamento e registro de acessos suspeitos, falhas de PIN e sondas de scanner deve rodar sempre no back-end, persistindo em banco e log rotativo fora do código-fonte.

---

## Decisões Arquiteturais

1. **Sistema de Tema Suave em 5 Paletas (`mobile_flutter/lib/theme/app_theme.dart`):**
   - Cinco paletas pastéis suaves (`verde`, `azul`, `coral`, `rosa`, `branco`) com animação suave (`themeAnimationDuration: 520ms`) no `MaterialApp`.
   - No modo `Transição (5 cores)`, as 5 abas principais alternam suavemente entre Verde Menta (`Hoje`), Azul Sereno (`Mensagens`), Coral Suave (`Finanças`), Rosa Blush (`Agenda`) e Branco Pérola (`Mais`).
2. **Motor de Prompt Evolutivo + Banco de Contexto FTS5 (`backend/app/ai/prompt_engine.py` + `db.py`):**
   - Novas tabelas `user_persona_traits` (traços aprendidos com contagem de evidências e confiança), `conversation_summaries` (resumo automático a cada 12 mensagens) e tabelas virtuais **SQLite FTS5** (`chat_messages_fts`, `memories_fts`) com fallback `LIKE`.
   - O prompt do sistema é montado dinamicamente em 4 camadas (Papel & Traços Evolutivos, Contexto FTS5 & Memórias, Protocolo Anti-Alucinação com números Python, Aprovação Humana).
3. **Middleware Global de Auditoria & Detecção de Invasões (`backend/app/security_audit.py` + `main.py`):**
   - Intercepta todas as requisições HTTP no back-end, extrai IP real (`X-Forwarded-For` / `X-Real-IP`), aplica headers defensivos (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`), classifica tentativas de invasão (`suspicious_probe` para paths `/.env`, `/.git`, `/wp-login`, SQLi `union select`, XSS, scanners `sqlmap`/`nikto`, `auth_rate_limited`, `invalid_webhook_token`, `auth_login_failed`) e grava em `security_audit_logs` + arquivo rotativo `security.log`.
   - Endpoints `GET /api/security/overview`, `GET /api/security/logs` e `GET /api/assistant/persona` alimentam a tela **Segurança, Auditoria & Evolução IA** no app.
