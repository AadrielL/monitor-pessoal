# Guia do Modo Casal, Leitor Nubank Automático, Voz e Biometria

Este guia mostra como você (**Adriel**) e a **Ludmylla Teixeira** configuram cada aparelho para usar o **Monitor Pessoal v0.2.0**.

---

## 1. Perfis e Senha/PIN Próprios (Adriel & Ludmylla)

O servidor já nasce com dois perfis prontos:
- **Adriel Morais** (`slug: adriel`, PIN inicial `APP_ACCESS_PIN`, padrão `1234`)
- **Ludmylla Teixeira** (`slug: ludmylla`, PIN inicial `PARTNER_DEFAULT_PIN`, padrão `1234`)

Na tela inicial do aplicativo:
1. Toque no perfil desejado (**Adriel** ou **Ludmylla**).
2. Entre com o PIN e preencha o **Onboarding guiado** (trabalho, estudos, rotina, gastos fixos, modo inicial e 1º sonho).
3. Troque o PIN padrão em **Mais → Configurações → Trocar PIN de Acesso**.

### Alternando entre `Meu Espaço` e `Casal`
- No topo da tela **Hoje**, toque na pílula **`Só Meu` ↔ `Casal`** (ou diga ao Assistente de Voz `"Ativar modo casal"` / `"Modo individual"`).
- No **Modo Casal**, entradas/saídas compartilhadas e sonhos do casal mostram quem lançou (**Adriel** ou **Ludmylla**). E-mails e WhatsApp continuam separados por perfil!

---

## 2. Desbloqueio por Digital ou Reconhecimento Facial (Samsung / Redmi / Moto E7)

1. Entre no seu perfil com seu PIN normalmente.
2. Vá em **Mais → Perfil & Biometria → Desbloqueio por Rosto / Digital** e ative a chave.
3. Confirme com seu rosto (Samsung) ou impressão digital.
4. Da próxima vez que abrir o app na tela de login, basta tocar em **Entrar com Digital / Rosto**!

---

## 3. Contabilizando Nubank e Outros Bancos pelas Notificações

O serviço nativo do app também lê notificações de bancos brasileiros (**Nubank, Inter, Mercado Pago, PicPay, Itaú, Bradesco, Next, Santander, Banco do Brasil, Caixa, C6 Bank e PagBank**):

1. Na **primeira abertura do app (`v0.2.2+`)**, o assistente já pede as permissões de **Microfone**, **Notificações** e **Segundo Plano sem Restrições**. Caso queira reabrir depois, vá em **Mais → Configurações → Assistente de Permissões do Celular**.
2. Ao entrar com o PIN do seu perfil (**Adriel** ou **Ludmylla**), o aplicativo **sincroniza o `WEBHOOK_TOKEN` automaticamente** com o servidor e ativa a captura de WhatsApp e Bancos se a permissão de notificações estiver liberada.
3. Caso queira ajustar depois (por exemplo, trocar se os gastos do banco vão para **Meu Espaço** ou **Modo Casal**), acesse **Mais → Configurações → Notificações Android** e toque em **Salvar Captura de Notificações**.
4. **O que entra automaticamente:** compras aprovadas, Pix enviados, Pix recebidos, transferências e estornos.
5. **O que é ignorado para proteger seu saldo:** compras recusadas, anúncios de empréstimo/limite e avisos de *"fatura fechada"* (para não duplicar compras já contabilizadas).

---

## 4. Assistente de Voz e Navegação no App

Toque no botão de **Microfone** no canto inferior direito para falar com o assistente (usando o reconhecedor nativo do Android `pt-BR` sem pesar na memória do Moto E7):

- **Navegar pelo app:** *"Abrir dashboard semanal"*, *"Dashboard mensal"*, *"Abrir sonhos"*, *"Ir para finanças"*, *"Abrir agenda"*, *"Ativar modo casal"*.
- **Lançar finanças:** *"Gastei 45 reais no mercado"*, *"Paguei 120 de internet pro casal"*, *"Recebi 800 de trabalho"*.
- **Criar tarefas e sonhos:** *"Anota tarefa revisar planilha amanhã"*, *"Novo sonho viagem de férias meta 4000 reais casal"*.
- **Perguntar ao agente:** *"Como está nossa semana financeira?"*, *"O que temos para hoje?"*.
