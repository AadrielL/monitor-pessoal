# ADR-001: Arquitetura Geral do Monitor Pessoal Multi-Agente

- **Status:** Aceito
- **Data:** 2026-12-02
- **Responsável:** Adriel Morais

## Contexto

O usuário precisa de um sistema pessoal de monitoramento hospedado em seu próprio PC Windows (7,8 GB RAM, GPU RX 580, Python 3.11/3.14, Ollama já instalado) e acessível de fora de casa em celulares que vão de um Redmi atual até um Moto E7 antigo (Android 10, 2 GB RAM, arquitetura `armeabi-v7a`).

Requisitos centrais:
1. Leitura e triagem de e-mails (IMAP) com detecção de boletos, faturas e Pix.
2. Captura de notificações do WhatsApp sem dependência obrigatória de apps pagos ou complexos.
3. Saúde financeira completa (lançamento rápido, orçamentos, score 0–100, importação CSV/Excel `.xlsx`/OFX).
4. Agenda (tarefas e datas/eventos recorrentes) e atualização de interesses (programações/eventos e notícias de programação/tecnologia via RSS/monitor de páginas).
5. IA Híbrida (privacidade local via Ollama + potência via Gemini API) e acesso externo seguro via VPS Hostinger.

## Decisão

Adotar uma arquitetura em monorepo com separação clara entre servidor, aplicativo nativo e deploy:

1. **Backend em `backend/`**: Python 3.11 + FastAPI + SQLite em modo WAL. Processo único leve, baixo consumo de RAM (~60–120 MB), sem exigir Docker ou banco externo pesado no PC.
2. **IA Híbrida em `backend/app/ai/`**:
   - Dados sensíveis (`privacy="private"` — WhatsApp, Finanças, E-mail) roteados prioritariamente para **Ollama local** (`qwen2.5:3b`).
   - Sínteses gerais (`privacy="general"` — interesses, notícias tech, briefing) roteadas prioritariamente para **Gemini API** (`gemini-2.5-flash`) com fallback para Ollama.
   - Fallback determinístico local (`local-rules`) para que o sistema nunca quebre offline.
3. **Aplicativo Mobile em `mobile_flutter/`**: Flutter Material 3 compilado por ABI (`armeabi-v7a` para Moto E7 e `arm64-v8a` para Redmi) via GitHub Actions na nuvem (evitando instalar Android Studio/SDK localmente). Inclui leitor nativo de notificações em Kotlin (`NotificationListenerService`) comunicando via `MethodChannel` + manutenção do webhook HTTP compatível com MacroDroid como reserva.
4. **Acesso Remoto em `deploy/`**: Hostinger VPS com Caddy (HTTPS automático) conectada ao PC via Tailscale (ou túnel SSH reverso), permitindo que o Moto E7 e o Redmi falem com o PC no 4G sem precisar manter VPN aberta no celular.

## Alternativas Consideradas

1. **Web App / PWA puro apenas no navegador:** Mais rápido inicialmente, mas depende obrigatoriamente de MacroDroid para capturar notificações do WhatsApp e entrega UX inferior no uso diário comparado a um app Flutter nativo.
2. **Instalar Android Studio + Flutter SDK no PC de 7,8 GB RAM:** Consumiria gigabytes extras e muita RAM durante Gradle builds locais; o build via GitHub Actions resolve com zero peso no PC.
3. **Microsserviços separados em Docker para cada agente:** Aumentaria o consumo de memória para > 1,5 GB sem benefício prático para uso individual.

## Consequências

- **Positivas:** Baixíssimo consumo no PC, app rápido e leve no Moto E7 e Redmi, captura nativa de notificações do WhatsApp no próprio app, privacidade financeira preservada localmente e build reprodutível na nuvem.
- **Negativas / Trade-offs:** Geração de novos APKs exige push para o GitHub Actions (ou instalação futura do Flutter SDK caso deseje compilar localmente); o PC precisa ficar ligado (ou com Wake-on-LAN) quando fora de casa.
- **Riscos e Mitigações:** Agressividade de economia de bateria na MIUI/HyperOS (Redmi) pode pausar o listener — mitigado com guia dedicado (`docs/guias/WHATSAPP_NOTIFICACOES.md`) e fallback HTTP compatível com MacroDroid.
