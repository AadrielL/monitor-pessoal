# ADR-003: Modo Casal (Adriel & Ludmylla), Leitor Bancário Automático, Voz Nativa e Biometria

- **Status:** Aceito
- **Data:** 2026-12-02
- **Responsável:** Adriel Morais

## Contexto

Na evolução v0.2.0, o aplicativo passa a ser utilizado por duas pessoas: **Adriel Morais** (Redmi e Moto E7) e **Ludmylla Teixeira** (Samsung). Surgem quatro necessidades adicionais:
1. Alternar facilmente entre visão individual (`personal`) e visão compartilhada do casal (`couple`), mantendo separação de e-mails/notificações individuais e organizando rotina, trabalho, estudos, objetivos e sonhos.
2. Dashboards em granularidade diária, semanal e mensal com histórico dia a dia.
3. Contabilização automática de gastos e valores recebidos do **Nubank** e principais bancos brasileiros a partir das notificações do Android, sem duplicações com avisos de fatura fechada ou recusas.
4. Agente assistente conversacional capaz de transcrever voz, falar respostas, navegar entre telas do aplicativo e proteger o acesso por perfil com senha/PIN e biometria/reconhecimento facial.

## Decisão

1. **Multi-usuário com escopo dual (`user_id` + `scope`)**:
   - Perfis iniciais em SQLite (`Adriel Morais` e `Ludmylla Teixeira`) com hash PBKDF2-SHA256 individual e sessão HMAC carregando `user_id` e `slug`.
   - Entidades financeiras, agenda e sonhos possuem `user_id` e `scope` (`personal` ou `couple`). No modo `couple`, o backend consolida os lançamentos `couple` e, opcionalmente, os lançamentos `personal` de quem habilitou `share_finance_with_partner = 1`, exibindo sempre quem registrou.
2. **Contabilização automática de notificações bancárias (Nubank + bancos BR)**:
   - O `WhatsAppNotificationListener.kt` já ativo no Android passa a escutar pacotes bancários brasileiros (`com.nu.production`, Inter, Mercado Pago, PicPay, Itaú, Bradesco, Santander, BB, Caixa, C6, PagBank) quando habilitado pelo usuário.
   - O backend (`bank_notifications.py`) aplica regras estritas: bloqueia recusas, ofertas e avisos de fatura fechada (evitando dupla contagem), extrai valor/estabelecimento/tipo (`income` vs `expense`), deduplica em janela curta e grava trilha auditável em `bank_notifications`.
3. **Transcrição e síntese de voz nativas no Android + fallback Multimodal no PC**:
   - Nos celulares (incluindo Moto E7 com 2 GB de RAM), `SpeechRecognizer` (`pt-BR` com resultados parciais) e `TextToSpeech` (`pt-BR`) rodam via `MethodChannel("com.monitorpessoal/voice")` sem aumentar o tamanho do APK nem exigir envio constante de áudio bruto pela rede.
   - Um endpoint opcional `POST /api/voice/transcribe` (via Gemini Multimodal REST) fica disponível para gravações de áudio quando `GEMINI_API_KEY` estiver ativa.
   - O `VoiceAssistantAgent` no servidor interpreta intenções de navegação, troca de modo casal/individual, lançamentos, tarefas e sonhos com resposta rápida, usando a IA híbrida para perguntas abertas.
4. **Biometria & Reconhecimento Facial Samsung / Android 10**:
   - `MainActivity` herda de `FlutterFragmentActivity` e utiliza `androidx.biometric:biometric:1.1.0` com `BIOMETRIC_STRONG or BIOMETRIC_WEAK` + botão de fallback `"Usar PIN / Senha"`, garantindo compatibilidade com reconhecimento facial no Samsung e leitor biométrico no Moto E7 (API 29).

## Consequências

- **Positivas:** Experiência personalizada para ambos os usuários, zero entrada manual para compras/Pix do Nubank, navegação por voz fluida e build do APK continua leve.
- **Negativas / Trade-offs:** Usuários precisam conceder acesso a notificações e microfone no Android e configurar `user_slug` no aparelho de cada pessoa.
