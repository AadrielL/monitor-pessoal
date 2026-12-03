# Documentação — Monitor Pessoal Multi-Agente

Bem-vindo à central de documentação do projeto **Monitor Pessoal** (v0.2.0). Toda mudança estrutural, decisão arquitetural e entrega de funcionalidade segue este mapa para manter o histórico rastreável entre o servidor no PC, os agentes de IA e o aplicativo Flutter.

## Mapa da Documentação

| Pasta / Arquivo | Finalidade | Quando atualizar |
| :--- | :--- | :--- |
| [Padrão de Versionamento](padroes/VERSIONAMENTO.md) | SemVer, formato obrigatório de commit (`Por que:` / `Como:`), branches e tags | Ao alterar regras de release ou esteira |
| [Padrão de Documentação](padroes/PADRAO_DOCUMENTACAO.md) | Organização de docs, ADRs, templates e checklist por entrega | Ao criar novos tipos de documentação |
| [Registro de Mudanças](historico/REGISTRO_MUDANCAS.md) | Histórico detalhado de cada commit (**O quê**, **Por quê**, **Como**) | **Automático** via `scripts/auto_commit.py` |
| [CHANGELOG.md](../CHANGELOG.md) | Resumo cronológico por versão SemVer | **Automático** via `scripts/auto_commit.py` |
| [ADR-001: Arquitetura Geral](adr/ADR-001-arquitetura-geral.md) | Decisão de stack base (FastAPI, SQLite WAL, IA híbrida, Flutter, VPS) | Quando houver mudança arquitetural |
| [ADR-002: Versionamento e Esteira](adr/ADR-002-versionamento-e-esteira-commits.md) | Regras de commit, hooks Git e automação | Quando o fluxo de commit mudar |
| [ADR-003: Modo Casal, Bancos, Voz e Biometria](adr/ADR-003-modo-casal-bancos-voz-biometria.md) | Multi-usuário Adriel/Ludmylla, Nubank automático, STT/TTS e BiometricPrompt | Quando evoluir recursos mobile/casal |
| [ADR-004: Copiloto ReAct, Estimativas e Gráficos](adr/ADR-004-copiloto-react-propostas-e-graficos.md) | Ferramentas ReAct, débitos estimados amarelos, aprovação humana e gráficos | Quando evoluir inteligência/planejamento |
| [ADR-005: Paleta Suave, Prompt Evolutivo & Auditoria](adr/ADR-005-prompts-adaptativos-contexto-fts5-e-auditoria.md) | 5 cores suaves, banco FTS5/persona e logs de segurança/invasão no back-end | Quando evoluir UX, contexto IA ou segurança |
| [Templates](templates/ADR_TEMPLATE.md) | Modelos prontos para ADR, Alteração e Sessão de Dev | Ao registrar nova decisão ou sessão |

## Guias Operacionais

- [Configuração das Variáveis de Ambiente (.env, PINs, Gemini, Ollama, IMAP)](guias/CONFIGURACAO_VARIAVEIS.md)
- [Docker Compose (PC ou VPS Hostinger com Nginx)](guias/DOCKER.md)
- [Modo Casal, Nubank Automático, Voz & Biometria](guias/MODO_CASAL_E_VOZ.md)
- [Acesso Remoto (Hostinger VPS + Tailscale)](guias/ACESSO_REMOTO.md)
- [Notificações do WhatsApp e Bancos (Android Nativo & MacroDroid)](guias/WHATSAPP_NOTIFICACOES.md)
- [Build do APK na Nuvem (GitHub Actions para Moto E7, Redmi e Samsung)](guias/BUILD_APK_NUVEM.md)
