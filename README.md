# Monitor Pessoal Multi-Agente

Sistema pessoal completo hospedado no seu PC Windows com aplicativo nativo **Flutter Android** (otimizado do **Moto E7** ao **Redmi**), **IA Híbrida** (**Ollama local** para privacidade + **Gemini API** para sínteses) e **6 agentes integrados**.

## O que ele faz

1. **Agente de E-mail (IMAP SSL):** lê sua caixa de entrada, resume mensagens importantes e detecta automaticamente boletos, faturas e Pix, criando lançamentos financeiros e lembretes de vencimento.
2. **Agente de WhatsApp (Nativo + Webhook):** o próprio aplicativo Flutter lê notificações do WhatsApp no celular (sem precisar de MacroDroid) e envia ao PC com triagem de urgência e deduplicação.
3. **Agente Financeiro:** Score de Saúde Financeira (0–100), fluxo mensal, orçamentos por categoria, alertas de contas vencendo e importador de planilhas/extratos **CSV, Excel (`.xlsx`) e OFX**.
4. **Agente de Tarefas & Datas:** organiza tarefas do dia/atrasadas e datas/eventos recorrentes anuais.
5. **Agente de Programações & Tech:** acompanha feeds **RSS/Atom** e páginas web (`web_watch`) de programação, tecnologia e eventos/programações com filtros por palavra-chave.
6. **Orquestrador & Chat IA:** gera o Briefing Diário e responde perguntas em linguagem natural cruzando todos os seus dados.

---

## Início Rápido (3 Passos)

1. **Configure suas credenciais no servidor:**
   Edite `backend\.env` (criado a partir de `backend\.env.example`) e preencha:
   - `APP_ACCESS_PIN` (troque o `1234` padrão)
   - `GEMINI_API_KEY` (opcional, para usar Gemini em pesquisas/resumos gerais)
   - `IMAP_USER` e `IMAP_PASSWORD` (Senha de App do Gmail de 16 dígitos)
2. **Suba o servidor no PC:**
   Dê um duplo clique em [`iniciar-servidor.bat`](iniciar-servidor.bat) — ele mostra automaticamente o endereço `http://<IP_DO_PC>:8765` para usar no Wi-Fi de casa.
3. **Gere o APK do App Flutter na nuvem:**
   Siga o guia [Build do APK na Nuvem](docs/guias/BUILD_APK_NUVEM.md) para compilar via GitHub Actions sem instalar nada pesado no PC.

---

## Governança, Versionamento e Documentação

Este projeto segue padrão rigoroso de versionamento e documentação rastreável em [`docs/`](docs/README.md):

- [Padrão de Versionamento e Commits](docs/padroes/VERSIONAMENTO.md)
- [Padrão de Documentação e ADRs](docs/padroes/PADRAO_DOCUMENTACAO.md)
- [Registro Histórico de Mudanças](docs/historico/REGISTRO_MUDANCAS.md)
- [Changelog SemVer](CHANGELOG.md)

Para registrar alterações usando a esteira automatizada (atualiza versão, changelog, registro histórico e valida testes):
```powershell
.\scripts\auto-commit.ps1 -Interactive
```

## Guias de Operação

- [Acesso Remoto (Hostinger VPS + Tailscale)](docs/guias/ACESSO_REMOTO.md)
- [Notificações do WhatsApp (Android Nativo & MacroDroid)](docs/guias/WHATSAPP_NOTIFICACOES.md)
- [Build do APK na Nuvem (Moto E7 & Redmi)](docs/guias/BUILD_APK_NUVEM.md)
