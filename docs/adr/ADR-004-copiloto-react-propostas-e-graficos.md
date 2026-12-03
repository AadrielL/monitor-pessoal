# ADR-004 — Copiloto Financeiro ReAct, Débitos Estimados Amarelos, Aprovação Humana e Gráficos Nativos

- **Status:** Aceito (`v0.3.0`)
- **Data:** 2026-12-03
- **Autores:** Adriel Morais + Engenheiro de IA

---

## Contexto

Com a evolução do uso pessoal e de casal (**Adriel** & **Ludmylla**), surgiram duas necessidades centrais:

1. **Gerenciar imprevistos e planejamento conversando:** situações reais como apreensão de veículo, oficina ou multas muitas vezes chegam sem valor exato na hora. O assistente precisa registrar o débito com valor **estimado em amarelo** (alertando para atualizar depois), usar o fluxo previsto em simulações (*"posso gastar X?"* / *"me dá um aval"*), lembrar desse assunto entre sessões e **nunca** gravar ou alterar finanças sozinho sem confirmação humana.
2. **Mais clareza visual no aplicativo Android:** gráficos leves e nativos que mostrem distribuição por categoria, evolução dos últimos 6 meses, ritmo acumulado no mês e comprometimento do saldo (pago + pendente + estimado amarelo), mantendo ótimo desempenho no **Moto E7**.

---

## Decisões Arquiteturais

1. **Orquestrador ReAct Híbrido com Ferramentas Determinísticas (`backend/app/agents/react_orchestrator.py`):**
   - Toda matemática financeira (saldos, somatórios, orçamentos, simulações de aval, tendências) é executada exclusivamente em Python contra o SQLite WAL. A LLM (`qwen2.5:3b` para dados privados via Ollama, `gemini-3.8-flash` para consultas gerais) orquestra decisões e explica resultados sem jamais "alucinar" contas.
   - Loop ReAct limitado (máximo 2 iterações de ferramenta para consultas abertas) para garantir latência baixa e baixo consumo de RAM no PC.
2. **Human-in-the-Loop via `assistant_proposals` (`backend/app/routers/assistant.py`):**
   - Alterações sugeridas pela conversa (novo débito estimado/exato, atualização de estimativa ou criação de lembrete) nascem como `status='pending'` em `assistant_proposals`.
   - O usuário revisa, pode editar o valor ou alternar a flag `is_estimated` no card do app, e decide entre **Confirmar** (`/approve`) ou **Recusar** (`/reject`).
3. **Débitos Estimados em Amarelo (`transactions.is_estimated = 1`) e Memória Episódica (`assistant_memories`):**
   - Débitos incertos carregam `estimated_min`, `estimated_max` e `needs_update_reason`, aparecem destacados em âmbar no painel **Hoje**, em **Finanças** e dentro de **Pedir Aval Financeiro**, e são automaticamente resolvidos (`/resolve-estimate`) junto com a memória vinculada assim que o valor real é informado.
4. **Gráficos CustomPainter Nativos (`mobile_flutter/lib/widgets/finance_charts.dart`):**
   - Implementados em `CustomPainter` puro (`CategoryDonutChart`, `CashflowSixMonthChart`, `MonthlyBurnLineChart` e `CommitmentGaugeBar`), sem bibliotecas externas pesadas, preservando APK enxuto e fluidez do Moto E7 ao Redmi/Samsung.

---

## Consequências

- **Positivas:** Impossível o agente alterar ou lançar dívidas sozinho; imprevistos sem valor conhecido não ficam invisíveis nem distorcem definitivamente o saldo; gráficos respondem offline/localmente em milissegundos usando `GET /api/analytics/charts`.
- **De atenção:** Como `assistant_proposals` e `transactions` continuam filtradas por `user_id` / `scope`, mensagens privadas no **Chat** respeitam o espaço selecionado (**Meu Espaço** vs **Casal**).
