# Padrão de Versionamento e Commits

Este documento define as regras oficiais de versionamento semântico, formato de commits, sincronização de versões entre módulos e uso da esteira automatizada no projeto **Monitor Pessoal**.

---

## 1. Versionamento Semântico (SemVer)

O projeto adota o formato **`MAJOR.MINOR.PATCH`** (ex.: `0.1.0`):

- **`MAJOR` (`X.0.0`)**: Mudanças incompatíveis na API, migrações de banco sem retrocompatibilidade ou reestruturação profunda do fluxo do app.
- **`MINOR` (`0.X.0`)**: Nova funcionalidade compatível (novo agente, nova tela no Flutter, novo importador financeiro, nova integração).
- **`PATCH` (`0.1.X`)**: Correções de bug, ajustes de UX, melhorias de documentação, refatorações internas e ajustes de CI.

### Arquivos de Versão Sincronizados

A versão única da verdade fica na raiz em [`VERSION`](../../VERSION). Sempre que houver `--bump` na esteira, os três pontos abaixo são atualizados juntos:

1. `VERSION` (raiz do monorepo)
2. `backend/app/version.py` (`APP_VERSION = "X.Y.Z"`)
3. `mobile_flutter/pubspec.yaml` (`version: X.Y.Z+<buildNumber>`, incrementando o `buildNumber` inteiro usado pelo Android)

---

## 2. Padrão Obrigatório de Commits

Todo commit (validado localmente pelo hook `.githooks/commit-msg` e no CI pelo GitHub Actions) **deve** seguir o modelo abaixo:

```text
<tipo>(<escopo>): <resumo imperativo curto em até 72 caracteres>

Por que: <motivação, problema resolvido ou necessidade do usuário>
Como: <decisão técnica e resumo objetivo de como a alteração foi feita>
Impacto: <módulos/arquivos afetados e verificações executadas>
```

### Regras do Cabeçalho

- **`<tipo>`** permitidos:
  - `feat`: nova funcionalidade para o usuário ou agente
  - `fix`: correção de erro ou comportamento inesperado
  - `docs`: alteração exclusivamente de documentação
  - `refactor`: reorganização interna sem mudar comportamento externo
  - `style`: formatação, CSS/tema ou ajustes visuais sem alteração lógica
  - `test`: criação ou ajuste de testes automatizados
  - `chore`: manutenção, dependências, limpeza e governança
  - `build`: alterações de build Android/Gradle/dependências
  - `ci`: pipelines GitHub Actions, hooks e scripts de automação
  - `perf`: otimização de memória, latência ou bateria
- **`<escopo>`**: módulo afetado em letras minúsculas (`governanca`, `backend`, `flutter`, `agentes`, `financas`, `deploy`, `ci`, `docs`, `geral`).
- **`<resumo>`**: frase curta no infinitivo/imperativo sem ponto final.

### Regras do Corpo (Obrigatório)

1. **`Por que:`** (ou **`Por quê:`**) — explica claramente o motivo da mudança.
2. **`Como:`** — descreve a solução implementada e escolhas técnicas.
3. **`Impacto:`** *(recomendado e gerado pela esteira)* — registra os módulos tocados e testes executados.

> Commits que não tenham cabeçalho válido ou que omitam `Por que:` / `Como:` são **bloqueados automaticamente** pelo hook `.githooks/commit-msg`.

---

## 3. Branches e Releases

- **`main`**: branch principal sempre estável e testável.
- **Branches de trabalho (quando houver desenvolvimento paralelo)**:
  - `feat/<nome-curto>` para novas funcionalidades
  - `fix/<nome-curto>` para correções
  - `docs/<nome-curto>` para documentação
  - `chore/<nome-curto>` para manutenção/infraestrutura
- **Tags e Releases**: tags no formato `vX.Y.Z` (ex.: `v0.2.0`) disparam automaticamente o build release no GitHub Actions e publicam os APKs do Moto E7 e do Redmi na aba *Releases*.

---

## 4. Como Usar a Esteira Automatizada de Commits

### Ativação única no repositório local
```powershell
.\scripts\setup-git-hooks.ps1
```

### Commit automatizado (recomendado após cada alteração)
```powershell
.\scripts\auto-commit.ps1 `
  -Type feat `
  -Scope backend `
  -Summary "adicionar filtro por categoria nas transacoes" `
  -Why "Facilitar a analise de gastos especificos no celular" `
  -How "Incluido parametro category na rota GET /api/finance/transactions e indice no SQLite" `
  -Bump patch
```

O script executa automaticamente:
1. Verifica se nenhum arquivo sensível (`.env`, `*.db`) está prestes a ser versionado.
2. Roda os testes do `backend` caso haja alterações Python e o `.venv` exista.
3. Sincroniza versão (se `-Bump` for `patch`, `minor` ou `major`).
4. Atualiza `CHANGELOG.md` e `docs/historico/REGISTRO_MUDANCAS.md` com **O quê**, **Por quê**, **Como**, arquivos e versão.
5. Faz `git add -A` e cria o commit padronizado (e tag/push se solicitado).

### Modo observador opcional (enquanto desenvolve)
```powershell
.\scripts\watch-changes.ps1
```
Monitora alterações salvas na pasta do projeto e oferece resumo rápido / disparo guiado da esteira sem sujar a branch principal acidentalmente.
