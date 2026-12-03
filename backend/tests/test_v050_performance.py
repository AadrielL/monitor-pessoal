"""Testes da v0.5.0: ReAct single-pass, rota determinística 0-LLM, SSE streaming, cache por epoch e arquivamento."""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from app.ai.router import HybridAIRouter
from app.db import get_db
from app.main import app
from app.services.cache import analytics_cache

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from archive_cold_data import run_archive  # noqa: E402


@pytest.fixture()
def client_v05(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    analytics_cache.clear()
    db_file = tmp_path / "test_v05.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("APP_ACCESS_PIN", "1234")
    monkeypatch.setenv("PARTNER_DEFAULT_PIN", "1234")
    monkeypatch.setenv("APP_SECRET_KEY", "test-v05-secret")
    monkeypatch.setenv("DISABLE_SCHEDULER", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    with TestClient(app) as tc:
        yield tc
    analytics_cache.clear()


def _auth_headers(client: TestClient) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"user_slug": "adriel", "pin": "1234"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_single_pass_react_calls_llm_at_most_once(
    client_v05: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = {"count": 0}

    async def counting_ollama(self, settings, prompt, system_prompt, temperature, max_tokens, model_override=None):
        calls["count"] += 1
        return "Resumo rápido gerado em 1 única chamada.", None

    async def offline_gemini(self, settings, prompt, system_prompt, temperature, max_tokens):
        return None, "offline"

    monkeypatch.setattr(HybridAIRouter, "_call_ollama", counting_ollama)
    monkeypatch.setattr(HybridAIRouter, "_call_gemini", offline_gemini)

    headers = _auth_headers(client_v05)
    resp = client_v05.post(
        "/api/assistant/react",
        headers=headers,
        json={
            "message": "Como estão minhas finanças, metas e categorias este mês?",
            "scope": "personal",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert calls["count"] == 1
    assert data["reply_text"] == "Resumo rápido gerado em 1 única chamada."
    assert data["latency_ms"] >= 1


def test_fast_deterministic_path_zero_llm_calls(
    client_v05: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = {"count": 0}

    async def fail_if_called(self, *args, **kwargs):
        calls["count"] += 1
        return "Não deveria chamar LLM", None

    monkeypatch.setattr(HybridAIRouter, "_call_ollama", fail_if_called)
    monkeypatch.setattr(HybridAIRouter, "_call_gemini", fail_if_called)

    headers = _auth_headers(client_v05)
    resp = client_v05.post(
        "/api/assistant/react",
        headers=headers,
        json={"message": "Qual meu saldo", "scope": "personal"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert calls["count"] == 0
    assert body["ai_provider"] == "fast-rules"
    assert body["model_tier"] == "deterministic"
    assert body["latency_ms"] >= 1
    assert "saldo" in body["reply_text"].lower()


def test_sse_chat_stream_emits_meta_token_done(
    client_v05: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def mocked_ollama(self, settings, prompt, system_prompt, temperature, max_tokens, model_override=None):
        return "Resposta streaming em PT-BR para seu acompanhamento.", None

    monkeypatch.setattr(HybridAIRouter, "_call_ollama", mocked_ollama)
    headers = _auth_headers(client_v05)

    events: list[dict] = []
    with client_v05.stream(
        "POST",
        "/api/assistant/chat/stream",
        headers=headers,
        json={"message": "Analise meus gastos da semana por favor", "scope": "personal"},
    ) as stream_resp:
        assert stream_resp.status_code == 200
        assert stream_resp.headers.get("content-type", "").startswith("text/event-stream")
        assert stream_resp.headers.get("x-accel-buffering") == "no"
        for line in stream_resp.iter_lines():
            if not line:
                continue
            text_line = line if isinstance(line, str) else line.decode("utf-8")
            if text_line.startswith("data:"):
                events.append(json.loads(text_line[5:].strip()))

    types = [e["type"] for e in events]
    assert types[0] == "meta"
    assert "token" in types
    assert types[-1] == "done"
    assert "streaming em PT-BR" in events[-1]["reply"]["content"]

    hist = client_v05.get("/api/assistant/chat", headers=headers).json()["items"]
    assert any("streaming em PT-BR" in row["content"] for row in hist if row["role"] == "assistant")


def test_analytics_cache_hits_and_invalidates_on_write(client_v05: TestClient) -> None:
    headers = _auth_headers(client_v05)
    today_iso = dt.date.today().isoformat()

    r1 = client_v05.get(f"/api/analytics/charts?scope=personal&date={today_iso}", headers=headers)
    assert r1.status_code == 200
    hits_after_first = analytics_cache.stats()["hits"]

    r2 = client_v05.get(f"/api/analytics/charts?scope=personal&date={today_iso}", headers=headers)
    assert r2.status_code == 200
    assert analytics_cache.stats()["hits"] == hits_after_first + 1

    # Escreve nova transação -> write epoch muda e cache invalida automaticamente
    create_resp = client_v05.post(
        "/api/finance/transactions",
        headers=headers,
        json={
            "type": "expense",
            "amount": 180.0,
            "description": "Compra Teste Cache",
            "category": "Alimentação",
            "date": today_iso,
            "status": "paid",
        },
    )
    assert create_resp.status_code in {200, 201}

    r3 = client_v05.get(f"/api/analytics/charts?scope=personal&date={today_iso}", headers=headers)
    assert r3.status_code == 200
    assert r3.json()["commitment_breakdown"]["paid_expense"] == 180.0


def test_system_performance_endpoint_and_cold_archive(
    client_v05: TestClient,
    tmp_path: Path,
) -> None:
    headers = _auth_headers(client_v05)

    # Insere registros antigos (120 dias) e recentes para validar arquivamento
    old_iso = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=120)).isoformat(timespec="seconds")
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    with get_db() as conn:
        conn.execute(
            "INSERT INTO chat_messages (user_id, scope, role, content, ai_provider, created_at) VALUES (1, 'personal', 'user', 'msg antiga', 'test', ?)",
            (old_iso,),
        )
        conn.execute(
            "INSERT INTO chat_messages (user_id, scope, role, content, ai_provider, created_at) VALUES (1, 'personal', 'user', 'msg recente', 'test', ?)",
            (now_iso,),
        )

    perf = client_v05.get("/api/system/performance", headers=headers)
    assert perf.status_code == 200
    pdata = perf.json()
    assert pdata["ok"] is True
    assert pdata["db_size_mb"] >= 0.0
    assert pdata["ollama_fast_model"]
    assert pdata["ollama_num_ctx"] >= 512
    assert pdata["archive_candidates_90d"]["chat_messages"] >= 1

    db_file = tmp_path / "test_v05.db"
    out_dir = tmp_path / "archives"

    dry = run_archive(db_file, out_dir, days=90, apply=False)
    assert dry["candidates"]["chat_messages"] == 1

    applied = run_archive(db_file, out_dir, days=90, apply=True)
    assert len(applied["archived_files"]) == 1
    assert Path(applied["archived_files"][0]["path"]).exists()

    with get_db() as conn:
        remaining = [r["content"] for r in conn.execute("SELECT content FROM chat_messages").fetchall()]
    assert remaining == ["msg recente"]
