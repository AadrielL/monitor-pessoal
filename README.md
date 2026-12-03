# Monitor Pessoal Multi-Agente (v0.4.0)

Sistema pessoal e de casal (**Adriel Morais & Ludmylla Teixeira**) hospedado no seu PC Windows com aplicativo nativo **Flutter Android** (compatível do **Moto E7** ao **Redmi** e **Samsung**), **IA Híbrida** (**Ollama local** para privacidade + **Gemini API** para sínteses) e agentes autônomos integrados.

## Principais Recursos

1. **Perfis + Modo Casal ou Separado + Onboarding Vivo:** perfis individuais com PIN próprio e desbloqueio por **Biometria / Reconhecimento Facial**; alterne em 1 toque entre **Meu Espaço** e **Casal**.
2. **Contabilização Automática Nubank & Bancos:** lê notificações de compras aprovadas, Pix enviados/recebidos e estornos direto no celular, ignorando recusas, spam e faturas fechadas para não duplicar.
3. **Dashboards Diário, Semanal e Mensal:** histórico dia a dia, gráfico semanal de 7 dias, comparativo mensal e check-ins diários de humor/energia.
4. **Objetivos & Sonhos:** metas pessoais ou do casal com barra de progresso, sugestão mensal de aporte e histórico de depósitos.
5. **Agente Assistente de Voz:** transcrição nativa `pt-BR`, resposta falada (`TextToSpeech`), lançamentos por voz e **navegação direta por comando dentro do app**.
6. **Copiloto Financeiro ReAct + Débitos Estimados + Gráficos:** converse para analisar cenários (*"me dá um aval"*), registrar imprevistos sem valor exato (destacados em **amarelo** até confirmar o valor real) com **aprovação humana** em cards editáveis, além de gráficos de categorias, fluxo de 6 meses e ritmo diário no painel.
7. **Agentes de E-mail (IMAP), WhatsApp, Agenda e Programações/Tech:** extrai boletos do e-mail, tria notificações do WhatsApp, organiza tarefas/datas e monitora RSS/sites de programação e eventos.

---

## Início Rápido (3 Passos)

1. **Configure suas credenciais no servidor:**
   Edite `backend\.env` seguindo o [Guia Completo de Variáveis de Ambiente](docs/guias/CONFIGURACAO_VARIAVEIS.md) (`APP_ACCESS_PIN`, `PARTNER_DEFAULT_PIN`, `GEMINI_API_KEY`, `IMAP_USER`/`IMAP_PASSWORD` e `WEBHOOK_TOKEN`).
2. **Suba o servidor no PC (Python direto ou Docker):**
   - **Via Docker (tudo em container):** abra o Docker Desktop e execute `docker compose up -d --build` (ou dê um duplo clique em [`iniciar-docker.bat`](iniciar-docker.bat)) — veja [`docs/guias/DOCKER.md`](docs/guias/DOCKER.md).
   - **Via Python local:** dê um duplo clique em [`iniciar-servidor.bat`](iniciar-servidor.bat) — ele mostra automaticamente o endereço `http://<IP_DO_PC>:8765` para usar no Wi-Fi de casa.
3. **Instale os APKs gerados no GitHub Actions:**
   Siga [Build do APK na Nuvem](docs/guias/BUILD_APK_NUVEM.md) e [Modo Casal, Nubank, Voz & Biometria](docs/guias/MODO_CASAL_E_VOZ.md).

---

## Governança, Versionamento e Documentação

- [Padrão de Versionamento e Commits](docs/padroes/VERSIONAMENTO.md)
- [Padrão de Documentação e ADRs](docs/padroes/PADRAO_DOCUMENTACAO.md)
- [Registro Histórico de Mudanças](docs/historico/REGISTRO_MUDANCAS.md)
- [ADR-004: Copiloto ReAct, Estimativas e Gráficos](docs/adr/ADR-004-copiloto-react-propostas-e-graficos.md)
- [ADR-005: Paleta Suave, Prompt Evolutivo & Auditoria](docs/adr/ADR-005-prompts-adaptativos-contexto-fts5-e-auditoria.md)
- [Changelog SemVer](CHANGELOG.md)

Para registrar alterações usando a esteira automatizada:
```powershell
.\scripts\auto-commit.ps1 -Interactive
```

## Guias de Operação

- [Configuração das Variáveis de Ambiente (.env)](docs/guias/CONFIGURACAO_VARIAVEIS.md)
- [Docker Compose e VPS Nginx](docs/guias/DOCKER.md)
- [Modo Casal, Leitor Nubank, Voz & Biometria](docs/guias/MODO_CASAL_E_VOZ.md)
- [Acesso Remoto (Hostinger VPS + Tailscale)](docs/guias/ACESSO_REMOTO.md)
- [Notificações do WhatsApp e Bancos](docs/guias/WHATSAPP_NOTIFICACOES.md)
- [Build do APK na Nuvem](docs/guias/BUILD_APK_NUVEM.md)
