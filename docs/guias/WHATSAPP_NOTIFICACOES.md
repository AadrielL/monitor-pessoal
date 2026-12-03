# Guia de Notificações do WhatsApp e Bancos (Android Nativo e MacroDroid)

O aplicativo **Monitor Pessoal** possui um serviço Android nativo (`WhatsAppNotificationListener`) que lê notificações de **WhatsApp / WhatsApp Business** e dos principais **bancos brasileiros (Nubank, Inter, Mercado Pago, PicPay, Itaú, Bradesco, Santander, BB, Caixa, C6, PagBank)** e envia tudo para o seu PC.

---

## 1. Ativando no Aplicativo Flutter (Recomendado)

1. Copie o valor de `WEBHOOK_TOKEN` que está dentro do arquivo `backend\.env` no seu PC.
2. Abra o aplicativo no celular (logado no seu perfil — **Adriel** ou **Ludmylla**) e vá em **Mais → Configurações**.
3. Toque em **Abrir Permissão de Notificações** e ative a chave para **Monitor Pessoal**.
4. Volte para o app, ative **Capturar WhatsApp** e/ou **Contabilizar Nubank / Bancos**, cole o `WEBHOOK_TOKEN` e toque em **Salvar Captura de Notificações**.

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
