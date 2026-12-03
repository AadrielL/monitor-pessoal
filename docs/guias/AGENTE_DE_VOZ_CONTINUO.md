# Guia do Agente de Voz Contínuo (Mãos Livres) — `v0.6.0`

O **Monitor Pessoal** possui uma barra persistente do **Agente de Voz** presente em todas as abas (`Hoje`, `Mensagens`, `Finanças`, `Agenda` e `Mais`), permitindo operar o app inteiro conversando por voz.

---

## 1. Como Funciona a Conversa Contínua

1. Toque em **Contínuo** (ou no microfone com o modo Contínuo ligado).
2. Fale naturalmente seu pedido ou pergunta.
3. O agente executa a ação (ou consulta o Copiloto ReAct), muda de tela se necessário e **responde falando**.
4. Assim que o Android termina de falar (`UtteranceProgressListener.onSpeakDone`), o microfone **reabre sozinho** após 350 ms para você continuar a conversa sem tocar na tela.
5. Para encerrar o loop contínuo, basta dizer **"parar de ouvir"**, **"encerrar conversa"** ou tocar em **Stop**. Após 2 períodos de silêncio seguidos, a escuta pausa sozinha para economizar bateria no Moto E7 e Redmi.

---

## 2. O Que Acontece Quando Fecha ou Minimiza o App?

Por **segurança, privacidade e exigência do Android** (além de poupar RAM e bateria):
- **Ao minimizar ou fechar o aplicativo**, o microfone e o TTS **desligam automaticamente** — nada fica gravando áudio em segundo plano com a tela desligada ou fora do app.
- Para continuar tendo acesso instantâneo **de fora do app**, a `v0.6.0` oferece dois atalhos opcionais:
  1. **Notificação fixa silenciosa** (*Configurações → Atalho de Voz na Barra de Notificações* ou na aba expansível do Agente de Voz): cria um cartão discreto na barra superior que, em **1 toque**, abre o app já ouvindo em Modo Contínuo.
  2. **Botão rápido do Android (`Voz Monitor`)**: puxe a central de atalhos rápidos do Android (*Quick Settings* ao lado do Wi-Fi/Lanterna), toque no lápis de editar e arraste o bloco **Voz Monitor** para cima.

---

## 3. Comandos Suportados por Voz

### Segurança Financeira (Confirmação Falada)
Ações de leitura e navegação acontecem na hora; **movimentações financeiras** (gastos, receitas, débitos estimados e aportes em metas) preparam uma proposta e perguntam antes de gravar:
- *"Gastei 45 reais no mercado"* → *"Diga 'sim' para confirmar ou 'cancela'."*
- *"Hoje minha moto foi apreendida e não sei o valor"* → Cria proposta em amarelo com estimativa e lembrete; confirme dizendo *"Sim"* (ou *"Sim com 780 reais"* se já souber o valor).
- *"Sim"* / *"Confirma"* / *"Confirmar com 50 reais pago"* → Grava imediatamente.
- *"Cancela"* / *"Não grava"* → Descarta sem alterar nada.

### Finanças, Sonhos, Tarefas e Caixa de Entrada
- *"Me dá um aval financeiro"* / *"Posso gastar 200 reais?"*
- *"O que está estimado para atualizar?"*
- *"O valor da moto ficou em 780 reais"* → seguido de *"Sim"*
- *"Anota tarefa pagar internet amanhã"*
- *"Concluir tarefa lavar capacete"*
- *"Novo sonho viajar no fim do ano meta 5000 reais"*
- *"Guardar 200 reais na meta viagem"* → seguido de *"Sim"*
- *"Ler mensagens pendentes"* / *"O que tem no WhatsApp?"*

### Controle do App, Aparência e Sistema
- *"Abrir finanças mensais"* / *"Abrir agenda"* / *"Abrir sonhos"* / *"Abrir chat"* / *"Abrir segurança"*
- *"Ativar modo casal"* / *"Modo individual"*
- *"Tema escuro"* / *"Tema claro"*
- *"Mudar paleta para rosa"* / *"Coloca no azul"* / *"Cor verde"* / *"Cor vermelha"* / *"Branco pérola"* / *"Paleta automática"*
- *"Sincronizar agentes"* / *"Verificar atualizações"*
- *"Parar de ouvir"* / *"Encerrar conversa"*
