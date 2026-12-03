# ADR-005 — Otimização de Latência do Agente, SSE Streaming, Cache por Epoch e Arquivamento Frio

- **Status:** Aceito (`v0.5.0`)
- **Contexto:** O sistema executa em um notebook Windows com **7,8 GB de RAM** e **Ollama em CPU**. Conversas e consultas tinham latência elevada por 4 motivos: (1) até 3 chamadas sequenciais ao LLM no orquestrador ReAct, (2) criação de `httpx.AsyncClient` sem pool, sem `keep_alive` e sem limite de `num_ctx`, (3) envio de JSON bruto no prompt sem prefixo estável de KV-cache e sem streaming, e (4) pós-processamento síncrono (FTS5/persona/resumo) travando a resposta HTTP.

## Decisões

1. **SQLite WAL + FTS5 no caminho quente (e NÃO Parquet em tempo real)**
   - Consultas de histórico, contexto FTS5 (`bm25`) e transações rodam em milissegundos no SQLite com `PRAGMA synchronous=NORMAL`, `temp_store=MEMORY`, `cache_size=-16000` e índices compostos.
   - Parquet exige gravação em lote e dependências (`pyarrow`) de 150–300 MB em memória, piorando a responsividade em chat/voz ao vivo.
   - Um script isolado (`scripts/archive_cold_data.py`) permite exportar mensagens/logs antigos (> 90 dias) para **Parquet (ZSTD)** (se `pyarrow` estiver instalado) ou **JSONL.gz**, seguido de `VACUUM`.

2. **ReAct Single-Pass + Tiered AI + Caminho Determinístico (`0-LLM`)**
   - Ferramentas Python rodam em **single-pass** antes da síntese (eliminando 2 chamadas LLM extras).
   - Consultas simples de status (`"Qual meu saldo"`) usam `fast-rules` determinístico sem aguardar o LLM.
   - Perguntas usuais usam `OLLAMA_FAST_MODEL` (`qwen2.5:1.5b` se instalado no Ollama) e planejamentos complexos usam `OLLAMA_MODEL` (`qwen2.5:3b` ou Gemini em assuntos gerais).

3. **Contexto Tabular Compacto + KV-Cache + Pool HTTP + Warmup**
   - `build_adaptive_system_prompt` coloca o bloco estático no início do `system_prompt` para reaproveitamento de KV-cache.
   - `_build_compact_context` reduz de ~900 tokens (JSON bruto) para ~150–220 tokens.
   - Pool compartilhado `httpx.AsyncClient`, `keep_alive: "20m"`, `num_ctx: 2048` e warmup assíncrono no boot.

4. **SSE Streaming + `BackgroundTasks` + Cache Invalidado por Write Epoch**
   - `POST /api/assistant/chat/stream` emite eventos `meta -> token -> done` em tempo real para o Flutter.
   - `evolve_user_persona`, FTS5 e resumo rolante rodam em `BackgroundTasks`.
   - `analytics_cache` (TTL 25s) usa `(db_path, write_epoch, ...)` para entrega sub-milissegundo sem risco de dados obsoletos.
   - No Flutter (`DashboardScreen`), cache local em `SharedPreferences` + `Future.wait` dão abertura instantânea no Redmi, Samsung e Moto E7.
