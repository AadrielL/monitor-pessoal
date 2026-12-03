# Padrão de Documentação do Projeto

Este guia define como estruturar, escrever e manter toda a documentação dentro de `docs/` para que qualquer agente ou pessoa desenvolvedora entenda **o que existe**, **por que foi decidido assim** e **como operar e evoluir** o sistema.

---

## 1. Estrutura Padrão de Pastas em `docs/`

```text
docs/
├── README.md                 # Índice mestre da documentação
├── padroes/                  # Regras permanentes de engenharia do projeto
│   ├── VERSIONAMENTO.md
│   └── PADRAO_DOCUMENTACAO.md
├── adr/                      # Architecture Decision Records (decisões técnicas)
│   ├── ADR-001-arquitetura-geral.md
│   └── ADR-002-versionamento-e-esteira-commits.md
├── templates/                # Modelos reutilizáveis para manter consistência
│   ├── ADR_TEMPLATE.md
│   ├── ALTERACAO_TEMPLATE.md
│   └── SESSAO_DEV_TEMPLATE.md
├── historico/                # Registro cronológico e diários de evolução
│   └── REGISTRO_MUDANCAS.md
└── guias/                    # Manuais passo a passo para o usuário final
    ├── ACESSO_REMOTO.md
    ├── WHATSAPP_NOTIFICACOES.md
    └── BUILD_APK_NUVEM.md
```

---

## 2. Regras de Escrita

1. **Idioma**: Português do Brasil (PT-BR) claro, direto e prático; termos técnicos consagrados (`FastAPI`, `Flutter`, `SQLite`, `IMAP`, `Webhook`, `SemVer`) mantêm sua grafia original.
2. **Cabeçalho e contexto**: Todo documento deve abrir com título (`#`) e um parágrafo explicando sua finalidade.
3. **Links relativos**: Use links Markdown relativos entre documentos de `docs/` para funcionarem tanto no VS Code quanto no GitHub.
4. **Exemplos reais**: Sempre inclua comandos executáveis exatamente compatíveis com Windows PowerShell e com caminhos entre aspas quando houver espaços.
5. **Segurança**: Nunca registrar senhas reais, chaves Gemini, senhas de app do Gmail ou tokens do webhook em documentos ou exemplos — use placeholders (`<SEU_TOKEN>`).

---

## 3. Ciclo de Vida de ADRs (Registros de Decisão Arquitetural)

Sempre que uma escolha técnica tiver impacto duradouro (ex.: banco de dados, biblioteca de IA, protocolo de comunicação mobile-PC, estratégia de deploy):

1. Copie `docs/templates/ADR_TEMPLATE.md` para `docs/adr/ADR-NNN-titulo-curto.md`.
2. Numere sequencialmente (`ADR-001`, `ADR-002`, `ADR-003`...).
3. Defina o status: `Proposto` | `Aceito` | `Substituído por ADR-XXX` | `Obsoleto`.
4. Preencha **Contexto**, **Decisão**, **Alternativas Consideradas** e **Consequências**.

---

## 4. Checklist de Documentação por Entrega

Antes de finalizar uma funcionalidade ou correção relevante:

- [ ] A mudança foi registrada pela esteira `scripts/auto_commit.py` (preenchendo `Por que` e `Como`)?
- [ ] `CHANGELOG.md` e `docs/historico/REGISTRO_MUDANCAS.md` receberam a entrada automaticamente?
- [ ] Se houve mudança na API ou configuração (`.env.example`), os guias em `docs/guias/` ou `README.md` foram atualizados?
- [ ] Se houve nova decisão estrutural, uma nova `ADR-NNN` foi criada?
