# Guia de Notificações do WhatsApp (App Flutter Nativo e MacroDroid)

O aplicativo **Monitor Pessoal** possui um serviço Android nativo (`WhatsAppNotificationListener`) que lê apenas notificações do WhatsApp/WhatsApp Business e envia para o seu servidor pessoal.

---

## 1. Ativando no Aplicativo Flutter (Recomendado)

1. Copie o valor de `WEBHOOK_TOKEN` que está dentro do arquivo `backend\.env` no seu PC.
2. Abra o aplicativo no celular e vá em **Mais → Configurações & WhatsApp Nativo**.
3. Toque em **Abrir Permissão de Notificações** e ative a chave para **Monitor Pessoal**.
4. Volte para o app, ative **Encaminhar notificações ao PC**, cole o `WEBHOOK_TOKEN` e toque em **Salvar Captura WhatsApp**.

### Dicas importantes para Xiaomi (Redmi — MIUI / HyperOS)
- A MIUI costuma encerrar serviços em segundo plano agressivamente:
  1. Vá em **Configurações → Apps → Gerenciar apps → Monitor Pessoal**.
  2. Ative **Início automático**.
  3. Em **Economia de bateria**, selecione **Sem restrições**.
- Em Android 13+/14+, caso o sistema bloqueie o botão "Acesso a notificações" por ter instalado o APK fora da Play Store:
  - Vá em **Configurações → Apps → Monitor Pessoal → menu (⋮ no canto superior direito) → Permitir configurações restritas**.

### Dicas para Moto E7 (Android 10)
- Em **Configurações → Bateria → Otimização de bateria**, marque **Monitor Pessoal** como **Não otimizar** para evitar cortes quando a tela desligar.

---

## 2. Opção Reserva: MacroDroid (caso prefira)

O endpoint `POST /api/webhooks/whatsapp` continua 100% compatível com o MacroDroid:
- **Gatilho:** Notificação Recebida → Aplicativo: `WhatsApp`
- **Ação:** Requisição HTTP (`POST`) para `<SUA_URL>/api/webhooks/whatsapp`
- **Cabeçalho:** `X-Webhook-Token: <SEU_WEBHOOK_TOKEN>`
- **Corpo (`application/json`):**
  ```json
  {"app":"WhatsApp","title":"{not_title}","sender":"{not_title}","message":"{not_text}"}
  ```
