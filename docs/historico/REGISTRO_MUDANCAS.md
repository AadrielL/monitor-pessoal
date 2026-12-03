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

## [2026-12-02 23:20] `v0.1.0` — `feat(flutter): criar aplicativo Android completo com leitor nativo de WhatsApp`

- **Por quê:** Entregar interface mobile usual do Moto E7 ao Redmi com captura direta de notificacoes sem depender de MacroDroid
- **Como foi feito:** Criado projeto Flutter Material 3 em mobile_flutter/ com 8 telas, cliente REST, MethodChannel e WhatsAppNotificationListener em Kotlin
- **Impacto / Verificação:** 34 arquivo(s) | checagem de arquivos e governança aprovada
- **Arquivos (34):**
  - `mobile_flutter/analysis_options.yaml`
  - `mobile_flutter/android/app/build.gradle`
  - `mobile_flutter/android/app/src/main/AndroidManifest.xml`
  - `mobile_flutter/android/app/src/main/kotlin/com/monitorpessoal/app/MainActivity.kt`
  - `mobile_flutter/android/app/src/main/kotlin/com/monitorpessoal/app/WhatsAppNotificationListener.kt`
  - `mobile_flutter/android/app/src/main/res/drawable/launch_background.xml`
  - `mobile_flutter/android/app/src/main/res/mipmap-hdpi/ic_launcher.png`
  - `mobile_flutter/android/app/src/main/res/mipmap-mdpi/ic_launcher.png`
  - `mobile_flutter/android/app/src/main/res/mipmap-xhdpi/ic_launcher.png`
  - `mobile_flutter/android/app/src/main/res/mipmap-xxhdpi/ic_launcher.png`
  - `mobile_flutter/android/app/src/main/res/mipmap-xxxhdpi/ic_launcher.png`
  - `mobile_flutter/android/app/src/main/res/values-night/styles.xml`
  - `mobile_flutter/android/app/src/main/res/values/styles.xml`
  - `mobile_flutter/android/build.gradle`
  - `mobile_flutter/android/gradle.properties`
  - `mobile_flutter/android/gradle/wrapper/gradle-wrapper.properties`
  - `mobile_flutter/android/settings.gradle`
  - `mobile_flutter/lib/main.dart`
  - `mobile_flutter/lib/screens/agenda_screen.dart`
  - `mobile_flutter/lib/screens/agents_screen.dart`
  - `mobile_flutter/lib/screens/chat_screen.dart`
  - `mobile_flutter/lib/screens/dashboard_screen.dart`
  - `mobile_flutter/lib/screens/finance_screen.dart`
  - `mobile_flutter/lib/screens/home_shell.dart`
  - `mobile_flutter/lib/screens/inbox_screen.dart`
  - *... e mais 9 arquivo(s)*

---

## [2026-12-02 23:22] `v0.1.0` — `ci(deploy): adicionar esteira GitHub Actions para APK, deploy VPS Hostinger e guias`

- **Por quê:** Permitir build automatico dos APKs Moto E7 e Redmi na nuvem, acesso remoto seguro fora de casa e documentacao completa de uso
- **Como foi feito:** Criados workflows CI e build-android, ajuste minSdk 24 no listener Kotlin, iniciar-servidor.bat, scripts VPS Hostinger/Tailscale/SSH e guias em docs/guias/
- **Impacto / Verificação:** 12 arquivo(s) | checagem de arquivos e governança aprovada
- **Arquivos (12):**
  - `.github/workflows/build-android.yml`
  - `.github/workflows/ci-qualidade-e-versionamento.yml`
  - `README.md`
  - `deploy/vps/Caddyfile`
  - `deploy/vps/setup-vps.sh`
  - `deploy/windows/instalar-inicializacao.ps1`
  - `deploy/windows/tunel-vps-ssh.ps1`
  - `docs/guias/ACESSO_REMOTO.md`
  - `docs/guias/BUILD_APK_NUVEM.md`
  - `docs/guias/WHATSAPP_NOTIFICACOES.md`
  - `iniciar-servidor.bat`
  - `mobile_flutter/android/app/src/main/kotlin/com/monitorpessoal/app/WhatsAppNotificationListener.kt`

---

## [2026-12-02 23:33] `v0.2.0` — `feat(backend): adicionar perfis Adriel e Ludmylla, modo casal/separado e onboarding`

- **Por quê:** Permitir uso conjunto ou individual pelo Adriel e pela Ludmylla Teixeira com senha propria e perfil vivo
- **Como foi feito:** Criado ADR-003, migracao SQLite para users/goals/checkins/bancos, seguranca por usuario em security.py e rotas de perfis e onboarding
- **Impacto / Verificação:** 9 arquivo(s) | pytest backend passou (14 passed, 1 warning in 5.34s)
- **Arquivos (9):**
  - `backend/.env.example`
  - `backend/app/config.py`
  - `backend/app/db.py`
  - `backend/app/main.py`
  - `backend/app/routers/auth.py`
  - `backend/app/routers/finance.py`
  - `backend/app/routers/users.py`
  - `backend/app/security.py`
  - `docs/adr/ADR-003-modo-casal-bancos-voz-biometria.md`

---

## [2026-12-02 23:37] `v0.2.0` — `feat(backend): adicionar leitor Nubank/bancos, sonhos e dashboards por periodo`

- **Por quê:** Contabilizar automaticamente notificacoes bancarias e oferecer historico diario/semanal/mensal com sonhos e check-ins
- **Como foi feito:** Criados bank_notifications.py, analytics.py e goals.py, além de atualizar rotas financeiras, agenda, inbox e dashboard com user_id e scope
- **Impacto / Verificação:** 11 arquivo(s) | pytest backend passou (14 passed, 1 warning in 5.36s)
- **Arquivos (11):**
  - `backend/app/agents/finance_agent.py`
  - `backend/app/agents/tasks_agent.py`
  - `backend/app/agents/whatsapp_agent.py`
  - `backend/app/main.py`
  - `backend/app/routers/agenda.py`
  - `backend/app/routers/dashboard.py`
  - `backend/app/routers/finance.py`
  - `backend/app/routers/goals.py`
  - `backend/app/routers/inbox.py`
  - `backend/app/services/analytics.py`
  - `backend/app/services/bank_notifications.py`

---

## [2026-12-02 23:39] `v0.2.0` — `feat(backend): implementar agente de voz, navegacao por comando e testes v0.2`

- **Por quê:** Permitir controle do app por voz, lancamentos falados, transcricao opcional e cobertura de testes do modo casal e Nubank
- **Como foi feito:** Criados VoiceAssistantAgent, router voice.py e suite test_v02_features.py com testes completos de perfis, bancos, sonhos e dashboards
- **Impacto / Verificação:** 6 arquivo(s) | pytest backend passou (18 passed, 1 warning in 6.75s)
- **Arquivos (6):**
  - `backend/app/agents/orchestrator.py`
  - `backend/app/agents/voice_agent.py`
  - `backend/app/main.py`
  - `backend/app/routers/agents.py`
  - `backend/app/routers/voice.py`
  - `backend/tests/test_v02_features.py`

---

## [2026-12-02 23:44] `v0.2.0` — `feat(flutter): adicionar modo casal, leitor Nubank, dashboards, voz e biometria`

- **Por quê:** Permitir uso por Adriel e Ludmylla com onboarding, leitor Nubank nativo, visao diaria/semanal/mensal, voz STT/TTS e biometria
- **Como foi feito:** Atualizados AndroidManifest, build.gradle, MainActivity (FlutterFragmentActivity/biometrics/voice), WhatsAppNotificationListener e telas Flutter
- **Impacto / Verificação:** 21 arquivo(s) | checagem de arquivos e governança aprovada
- **Arquivos (21):**
  - `mobile_flutter/android/app/build.gradle`
  - `mobile_flutter/android/app/src/main/AndroidManifest.xml`
  - `mobile_flutter/android/app/src/main/kotlin/com/monitorpessoal/app/MainActivity.kt`
  - `mobile_flutter/android/app/src/main/kotlin/com/monitorpessoal/app/WhatsAppNotificationListener.kt`
  - `mobile_flutter/lib/main.dart`
  - `mobile_flutter/lib/screens/agenda_screen.dart`
  - `mobile_flutter/lib/screens/dashboard_screen.dart`
  - `mobile_flutter/lib/screens/finance_screen.dart`
  - `mobile_flutter/lib/screens/goals_screen.dart`
  - `mobile_flutter/lib/screens/home_shell.dart`
  - `mobile_flutter/lib/screens/login_screen.dart`
  - `mobile_flutter/lib/screens/more_screen.dart`
  - `mobile_flutter/lib/screens/onboarding_screen.dart`
  - `mobile_flutter/lib/screens/profile_screen.dart`
  - `mobile_flutter/lib/screens/settings_screen.dart`
  - `mobile_flutter/lib/screens/voice_assistant_screen.dart`
  - `mobile_flutter/lib/services/api_client.dart`
  - `mobile_flutter/lib/services/biometric_bridge.dart`
  - `mobile_flutter/lib/services/notification_bridge.dart`
  - `mobile_flutter/lib/services/voice_bridge.dart`
  - `mobile_flutter/test/widget_test.dart`

---

## [2026-12-02 23:45] `v0.2.0` — `docs(guias): documentar modo casal, captura automatica Nubank, voz e biometria`

- **Por quê:** Facilitar configuracao dos celulares Samsung, Redmi e Moto E7 para Adriel e Ludmylla
- **Como foi feito:** Criado MODO_CASAL_E_VOZ.md e atualizados WHATSAPP_NOTIFICACOES.md, docs/README.md e README.md
- **Impacto / Verificação:** 4 arquivo(s) | checagem de arquivos e governança aprovada
- **Arquivos (4):**
  - `README.md`
  - `docs/README.md`
  - `docs/guias/MODO_CASAL_E_VOZ.md`
  - `docs/guias/WHATSAPP_NOTIFICACOES.md`

---

## [2026-12-02 23:48] `v0.2.1` — `fix(ci): gerar local.properties antes do gradle wrapper no build APK`

- **Por quê:** Corrigir falha do Gradle ao avaliar settings.gradle sem local.properties no runner Ubuntu
- **Como foi feito:** Reordenados passos do build-android.yml para rodar flutter pub get/analyze/test primeiro e criar local.properties com FLUTTER_ROOT e ANDROID_HOME
- **Impacto / Verificação:** 1 arquivo(s) | checagem de arquivos e governança aprovada
- **Arquivos (1):**
  - `.github/workflows/build-android.yml`

---

## [2026-12-02 23:57] `v0.2.1` — `docs(guias): adicionar guia completo de configuracao das variaveis de ambiente`

- **Por quê:** Orientar passo a passo como preencher PINs, chaves, Gemini, Ollama, IMAP e webhook no backend/.env
- **Como foi feito:** Criado docs/guias/CONFIGURACAO_VARIAVEIS.md e adicionados links no README.md e docs/README.md
- **Impacto / Verificação:** 3 arquivo(s) | checagem de arquivos e governança aprovada
- **Arquivos (3):**
  - `README.md`
  - `docs/README.md`
  - `docs/guias/CONFIGURACAO_VARIAVEIS.md`

---

## [2026-12-03 11:40] `v0.2.1` — `feat(backend): suportar Gemini 3.8 Flash e subdominio monitor.viaamoris.com.br`

- **Por quê:** Atender o modelo gemini-3.8-flash com header x-goog-api-key, resiliencia contra 503 e preservar o site atual em viaamoris.com.br
- **Como foi feito:** Atualizados config.py, .env.example, router.py (fallback 3.5-flash/lite), voice.py e deploy/vps/Caddyfile para monitor.viaamoris.com.br
- **Impacto / Verificação:** 5 arquivo(s) | pytest backend passou (18 passed, 1 warning in 6.81s)
- **Arquivos (5):**
  - `backend/.env.example`
  - `backend/app/ai/router.py`
  - `backend/app/config.py`
  - `backend/app/routers/voice.py`
  - `deploy/vps/Caddyfile`

---

## [2026-12-03 12:04] `v0.2.2` — `feat(mobile): pedir permissoes na primeira abertura e auto-sincronizar webhook`

- **Por quê:** Permitir liberar microfone, notificacoes (WhatsApp e Nubank) e segundo plano logo na primeira abertura do app e eliminar a copia manual do WEBHOOK_TOKEN nos celulares.
- **Como foi feito:** Adiciona canal nativo Android com.monitorpessoal/permissions, tela inicial PermissionsSetupScreen, retorno autenticado de webhook_token em /api/system/status e auto-configuracao pos-login.
- **Impacto / Verificação:** 12 arquivo(s) | pytest backend passou (19 passed, 1 warning in 10.42s)
- **Arquivos (12):**
  - `backend/app/routers/agents.py`
  - `backend/tests/test_v02_features.py`
  - `docs/guias/CONFIGURACAO_VARIAVEIS.md`
  - `docs/guias/MODO_CASAL_E_VOZ.md`
  - `docs/guias/WHATSAPP_NOTIFICACOES.md`
  - `mobile_flutter/android/app/src/main/AndroidManifest.xml`
  - `mobile_flutter/android/app/src/main/kotlin/com/monitorpessoal/app/MainActivity.kt`
  - `mobile_flutter/lib/main.dart`
  - `mobile_flutter/lib/screens/permissions_setup_screen.dart`
  - `mobile_flutter/lib/screens/settings_screen.dart`
  - `mobile_flutter/lib/services/permissions_bridge.dart`
  - `mobile_flutter/test/widget_test.dart`

---

## [2026-12-03 12:07] `v0.2.3` — `fix(test): rolar ListView no teste do assistente de permissoes`

- **Por quê:** Corrigir falha do flutter test no GitHub Actions causada por itens fora da viewport padrao 800x600 no ListView.
- **Como foi feito:** Usa tester.scrollUntilVisible antes de validar o terceiro card de bateria e tocar no botao Continuar para o Login.
- **Impacto / Verificação:** 1 arquivo(s) | checagem de arquivos e governança aprovada
- **Arquivos (1):**
  - `mobile_flutter/test/widget_test.dart`

---

## [2026-12-03 12:26] `v0.2.3` — `feat(docker): empacotar servidor e Ollama com Docker Compose e Nginx`

- **Por quê:** Permitir subir todo o backend e o Ollama com um unico comando docker compose no PC ou na VPS Hostinger com Nginx.
- **Como foi feito:** Adiciona backend/Dockerfile, .dockerignore, docker-compose.yml (backend, ollama e ollama-init), iniciar-docker.bat, deploy/vps/nginx-monitor.conf, guia DOCKER.md e smoke test Docker no CI.
- **Impacto / Verificação:** 9 arquivo(s) | checagem de arquivos e governança aprovada
- **Arquivos (9):**
  - `.github/workflows/ci-qualidade-e-versionamento.yml`
  - `README.md`
  - `backend/.dockerignore`
  - `backend/Dockerfile`
  - `deploy/vps/nginx-monitor.conf`
  - `docker-compose.yml`
  - `docs/README.md`
  - `docs/guias/DOCKER.md`
  - `iniciar-docker.bat`

---

## [2026-12-03 12:38] `v0.2.3` — `feat(docker): adicionar modo leve WSL2 sem Docker Desktop e sem duplicar Ollama`

- **Por quê:** Permitir rodar o monitor-backend diretamente no Docker Engine nativo do Ubuntu WSL2 com volume ext4 para SQLite e reaproveitando o Ollama do Windows sem pesar na RAM.
- **Como foi feito:** Adiciona docker-compose.wsl.yml com volume monitor_data, scripts/subir-wsl.sh, iniciar-wsl.bat, secao WSL2 em docs/guias/DOCKER.md e validacao compose no CI.
- **Impacto / Verificação:** 5 arquivo(s) | checagem de arquivos e governança aprovada
- **Arquivos (5):**
  - `.github/workflows/ci-qualidade-e-versionamento.yml`
  - `docker-compose.wsl.yml`
  - `docs/guias/DOCKER.md`
  - `iniciar-wsl.bat`
  - `scripts/subir-wsl.sh`

---

## [2026-12-03 12:48] `v0.2.3` — `fix(docker): usar network_mode host no WSL2 mirrored para conectar ao Ollama`

- **Por quê:** Permitir que o container monitor-backend no WSL2 com networkingMode=mirrored alcance o Ollama do Windows em 127.0.0.1:11434 e atenda na porta 8765 do Wi-Fi.
- **Como foi feito:** Atualiza docker-compose.wsl.yml com network_mode host e !reset em ports/extra_hosts, e ajusta scripts/subir-wsl.sh para detectar 127.0.0.1:11434 primeiro.
- **Impacto / Verificação:** 2 arquivo(s) | checagem de arquivos e governança aprovada
- **Arquivos (2):**
  - `docker-compose.wsl.yml`
  - `scripts/subir-wsl.sh`

---

## [2026-12-03 13:52] `v0.3.0` — `feat(copilot): adicionar orquestrador ReAct, debitos estimados amarelos e graficos`

- **Por quê:** Permitir gerenciar financas conversando com o assistente via ferramentas ReAct, registrar debitos estimados em amarelo com aprovacao humana e visualizar graficos detalhados.
- **Como foi feito:** Adiciona colunas is_estimated e tabelas assistant_proposals/memories, ReActOrchestrator com aval financeiro, endpoints /api/assistant/* e /api/analytics/charts, widgets de graficos e aprovacao no Flutter e ADR-004.
- **Impacto / Verificação:** 23 arquivo(s) | pytest backend passou (21 passed, 1 warning in 8.47s)
- **Arquivos (23):**
  - `README.md`
  - `backend/app/agents/finance_agent.py`
  - `backend/app/agents/react_orchestrator.py`
  - `backend/app/agents/voice_agent.py`
  - `backend/app/db.py`
  - `backend/app/main.py`
  - `backend/app/routers/agents.py`
  - `backend/app/routers/assistant.py`
  - `backend/app/routers/dashboard.py`
  - `backend/app/routers/finance.py`
  - `backend/app/services/analytics.py`
  - `backend/tests/test_v03_react_copilot.py`
  - `docs/README.md`
  - `docs/adr/ADR-004-copiloto-react-propostas-e-graficos.md`
  - `mobile_flutter/lib/screens/chat_screen.dart`
  - `mobile_flutter/lib/screens/dashboard_screen.dart`
  - `mobile_flutter/lib/screens/finance_screen.dart`
  - `mobile_flutter/lib/screens/more_screen.dart`
  - `mobile_flutter/lib/screens/voice_assistant_screen.dart`
  - `mobile_flutter/lib/services/api_client.dart`
  - `mobile_flutter/lib/widgets/copilot_widgets.dart`
  - `mobile_flutter/lib/widgets/finance_charts.dart`
  - `mobile_flutter/test/widget_test.dart`

---

## [2026-12-03 14:05] `v0.4.0` — `feat(system): paleta suave 5 cores, prompt evolutivo FTS5 e auditoria de seguranca`

- **Por quê:** Atender preferencias visuais suaves de cores, evoluir o system prompt com memoria indexada FTS5 e monitorar tentativas de invasao e requisicoes no backend.
- **Como foi feito:** Cria app_theme.dart com transicao nas 5 cores suaves, prompt_engine.py com user_persona_traits/FTS5, security_audit.py com middleware global e tela de auditoria no Flutter.
- **Impacto / Verificação:** 19 arquivo(s) | pytest backend passou (23 passed, 1 warning in 14.06s)
- **Arquivos (19):**
  - `README.md`
  - `backend/app/agents/react_orchestrator.py`
  - `backend/app/ai/prompt_engine.py`
  - `backend/app/db.py`
  - `backend/app/main.py`
  - `backend/app/routers/auth.py`
  - `backend/app/routers/security.py`
  - `backend/app/security_audit.py`
  - `backend/tests/test_v04_persona_and_security.py`
  - `docs/README.md`
  - `docs/adr/ADR-005-prompts-adaptativos-contexto-fts5-e-auditoria.md`
  - `mobile_flutter/lib/main.dart`
  - `mobile_flutter/lib/screens/home_shell.dart`
  - `mobile_flutter/lib/screens/more_screen.dart`
  - `mobile_flutter/lib/screens/security_audit_screen.dart`
  - `mobile_flutter/lib/screens/settings_screen.dart`
  - `mobile_flutter/lib/services/api_client.dart`
  - `mobile_flutter/lib/theme/app_theme.dart`
  - `mobile_flutter/test/widget_test.dart`

---

## [2026-12-03 14:24] `v0.4.1` — `feat(updates): adicionar checagem automatica de atualizacoes no app e servidor`

- **Por quê:** Permitir que o app Android e o servidor PC/WSL2 detectem novas versoes no GitHub Releases automaticamente e baixem o APK exato do aparelho.
- **Como foi feito:** Adicionado endpoint GET /api/system/updates com cache e fallback offline, deteccao de ABI nativa no Android, banner e verificador de atualizacao no Flutter, sincronizacao de lib/version.dart e scripts check_updates.py e atualizar-wsl.sh.
- **Impacto / Verificação:** 19 arquivo(s) | pytest backend passou (26 passed, 1 warning in 13.26s)
- **Arquivos (19):**
  - `atualizar-servidor.bat`
  - `backend/app/config.py`
  - `backend/app/routers/agents.py`
  - `backend/app/services/updates.py`
  - `backend/tests/test_v041_updates.py`
  - `docs/guias/BUILD_APK_NUVEM.md`
  - `mobile_flutter/android/app/src/main/kotlin/com/monitorpessoal/app/MainActivity.kt`
  - `mobile_flutter/lib/screens/dashboard_screen.dart`
  - `mobile_flutter/lib/screens/settings_screen.dart`
  - `mobile_flutter/lib/services/api_client.dart`
  - `mobile_flutter/lib/services/permissions_bridge.dart`
  - `mobile_flutter/lib/services/update_service.dart`
  - `mobile_flutter/lib/version.dart`
  - `mobile_flutter/lib/widgets/update_banner.dart`
  - `mobile_flutter/test/widget_test.dart`
  - `scripts/atualizar-wsl.sh`
  - `scripts/auto_commit.py`
  - `scripts/check_updates.py`
  - `scripts/validate_commits.py`

---

## [2026-12-03 15:00] `v0.5.0` — `feat(perf): otimizar orquestrador single-pass, SSE streaming, cache e sqlite`

- **Por quê:** Reduzir drasticamente a latencia do agente no Ollama local e deixar o app mais fluido inclusive no Moto E7, mantendo SQLite FTS5 no caminho quente e arquivamento frio opcional em Parquet.
- **Como foi feito:** Eliminadas chamadas redundantes do ReAct, compactado contexto tabular com prefixo estavel de KV-cache, adicionado keep_alive/num_ctx/pool HTTP, roteamento multi-modelo 1.5b/3b, SSE streaming no backend e Flutter, BackgroundTasks, cache TTL invalidado por epoch de escrita, cache local no dashboard e script archive_cold_data.py.
- **Impacto / Verificação:** 20 arquivo(s) | pytest backend passou (31 passed, 1 warning in 9.56s)
- **Arquivos (20):**
  - `backend/app/agents/react_orchestrator.py`
  - `backend/app/agents/voice_agent.py`
  - `backend/app/ai/prompt_engine.py`
  - `backend/app/ai/router.py`
  - `backend/app/config.py`
  - `backend/app/db.py`
  - `backend/app/main.py`
  - `backend/app/routers/agents.py`
  - `backend/app/routers/assistant.py`
  - `backend/app/routers/dashboard.py`
  - `backend/app/routers/voice.py`
  - `backend/app/services/cache.py`
  - `backend/tests/test_v050_performance.py`
  - `docs/adr/ADR-005-otimizacao-latencia-sse-cache-e-arquivamento.md`
  - `mobile_flutter/lib/screens/chat_screen.dart`
  - `mobile_flutter/lib/screens/dashboard_screen.dart`
  - `mobile_flutter/lib/services/api_client.dart`
  - `mobile_flutter/lib/widgets/common_widgets.dart`
  - `mobile_flutter/test/widget_test.dart`
  - `scripts/archive_cold_data.py`

---

## [2026-12-03 18:42] `v0.6.0` — `feat(voice): agente de voz continuo maos livres com controle total do app`

- **Por quê:** Permitir operar todo o aplicativo apenas conversando por voz em loop continuo com confirmacao falada de seguranca e atalho rapido fora do app sem drenar bateria.
- **Como foi feito:** Adicionado barra persistente VoiceAgentDock com loop TTS UtteranceProgressListener, confirmacao ou cancelamento por voz de propostas, controle de tarefas/metas/inbox/temas por voz, pausa automatica ao minimizar e atalho em notificacao fixa + Quick Settings Tile.
- **Impacto / Verificação:** 14 arquivo(s) | pytest backend passou (33 passed, 1 warning in 13.39s)
- **Arquivos (14):**
  - `backend/app/agents/react_orchestrator.py`
  - `backend/app/agents/voice_agent.py`
  - `backend/app/routers/voice.py`
  - `backend/tests/test_v060_handsfree_voice.py`
  - `docs/guias/AGENTE_DE_VOZ_CONTINUO.md`
  - `mobile_flutter/android/app/src/main/AndroidManifest.xml`
  - `mobile_flutter/android/app/src/main/kotlin/com/monitorpessoal/app/MainActivity.kt`
  - `mobile_flutter/android/app/src/main/kotlin/com/monitorpessoal/app/VoiceQuickTileService.kt`
  - `mobile_flutter/lib/screens/home_shell.dart`
  - `mobile_flutter/lib/screens/settings_screen.dart`
  - `mobile_flutter/lib/services/api_client.dart`
  - `mobile_flutter/lib/services/voice_bridge.dart`
  - `mobile_flutter/lib/widgets/voice_agent_dock.dart`
  - `mobile_flutter/test/widget_test.dart`

---
