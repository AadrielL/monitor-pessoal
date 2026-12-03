# ADR-002: Padrão de Versionamento e Esteira Automatizada de Commits

- **Status:** Aceito
- **Data:** 2026-12-02
- **Responsável:** Adriel Morais

## Contexto

O projeto evolui rapidamente entre múltiplos domínios (governança, backend Python, agentes de IA, app Flutter/Kotlin e infraestrutura VPS). Sem uma regra automática desde o dia zero, histórico Git, números de versão entre backend e app Android, `CHANGELOG.md` e documentação de mudanças ficam dessincronizados.

## Decisão

Adotar uma esteira automatizada composta por:

1. **SemVer centralizado em `VERSION`**, sincronizado com `backend/app/version.py` e `mobile_flutter/pubspec.yaml`.
2. **Formato obrigatório de commit** (`<tipo>(<escopo>): <resumo>`) com seções estruturadas `Por que:`, `Como:` e `Impacto:`.
3. **Hook local `.githooks/commit-msg`** (ativado via `scripts/setup-git-hooks.ps1`) para bloquear commits fora do padrão já na estação de trabalho.
4. **Orquestrador `scripts/auto_commit.py`** (e wrapper `scripts/auto-commit.ps1`) que realiza checagens pré-commit, sincroniza versões quando solicitado (`--bump`), registra automaticamente a mudança em `CHANGELOG.md` e `docs/historico/REGISTRO_MUDANCAS.md` (respondendo **O quê**, **Por quê**, **Como** e arquivos afetados) e cria o commit/tag padronizados.
5. **Validador compartilhado `scripts/validate_commits.py`** executado também no GitHub Actions.

## Alternativas Consideradas

1. **Apenas `commitlint` via Node/npm:** Exigiria `node_modules` na raiz para um projeto principalmente Python/Flutter; solução em Python stdlib + shell hook roda nativamente sem dependências extras.
2. **Commits livres com atualização manual de changelog:** Propenso a esquecimento e perda de rastreabilidade do "por quê" e "como" de cada decisão.

## Consequências

- **Positivas:** Histórico legível para humanos e agentes, changelog e registro de alterações sempre em dia, bloqueio de arquivos sensíveis (`.env`, `*.db`) antes do commit e versões alinhadas entre PC e Android.
- **Negativas / Trade-offs:** Commits rápidos ad-hoc via `git commit -m "wip"` são rejeitados pelo hook local, incentivando o uso de `scripts/auto_commit.py` ou mensagens completas.
