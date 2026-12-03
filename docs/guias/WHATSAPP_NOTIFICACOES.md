# Guia de Notificações do WhatsApp e Bancos (Android Nativo e MacroDroid)

O aplicativo **Monitor Pessoal** possui um serviço Android nativo (`WhatsAppNotificationListener`) que lê notificações de **WhatsApp / WhatsApp Business** e dos principais **bancos brasileiros (Nubank, Inter, Mercado Pago, PicPay, Itaú, Bradesco, Santander, BB, Caixa, C6, PagBank)** e envia tudo para o seu PC.

---

## 1. Ativando no Aplicativo Flutter (Recomendado — Automático na `v0.2.2+`)

1. Ao abrir o aplicativo pela **primeira vez**, o **Assistente de Permissões do Celular** já solicita automaticamente **Microfone**, **Acesso às Notificações** e **Segundo Plano sem Restrições (Bateria)**.
2. Toque em **Liberar Notificações** e ative a chave para **Monitor Pessoal** *(em Samsung/Redmi Android 13+, se estiver bloqueado, use o botão **Abrir Info do App → menu (⋮) → Permitir configurações restritas**)*.
3. Avance para o **Login** e entre com seu perfil (**Adriel** ou **Ludmylla**): o aplicativo **sincroniza o `WEBHOOK_TOKEN` do servidor automaticamente** e já habilita a captura do **WhatsApp** e do **Nubank/Bancos** sem precisar copiar tokens manualmente.
4. Para revisar ou ajustar manualmente a qualquer momento, acesse **Mais → Configurações → Notificações Android** (ou **Assistente de Permissões do Celular**).

### Dicas para Samsung (One UI — aparelho da Ludmylla)
- Para o sistema não suspender o serviço em segundo plano:
  1. Vá em **Configurações → Aplicativos → Monitor Pessoal → Bateria**.
  2. Selecione **Não restrito**.
- Em Android 13+/14+, caso "Acesso a notificações" apareça bloqueado por ser APK fora da Play Store:
  - **Configurações → Aplicativos → Monitor Pessoal → menu (⋮) → Permitir configurações restritas**.

### Dicas para Xiaomi (Redmi — MIUI / HyperOS)
1. **Configurações → Apps → Gerenciar apps → Monitor Pessoal**: ative **Início automático** e marque **Economia de bateria → Sem restrições**.
2. Em Android 13+, libere também **Permitir configurações restritas** no menu (⋮) do app.

### Dicas para Moto E7 (Android 10)
- **Configurações → Bateria → Otimização de bateria → Todos os apps → Monitor Pessoal → Não otimizar**.

---

## 2. Opção Reserva: MacroDroid

Os endpoints `POST /api/webhooks/whatsapp` e `POST /api/webhooks/bank-notification` também funcionam com MacroDroid:
- **Cabeçalho:** `X-Webhook-Token: <SEU_WEBHOOK_TOKEN>`
- **WhatsApp:** `{"app":"WhatsApp","user_slug":"adriel","title":"{not_title}","message":"{not_text}"}`
- **Nubank:** `{"package":"com.nu.production","user_slug":"adriel","scope":"personal","title":"{not_title}","message":"{not_text}"}`
