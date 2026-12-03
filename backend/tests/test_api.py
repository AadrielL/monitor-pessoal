"""Testes integrados da API FastAPI, autenticação dupla, webhook WhatsApp e agentes."""

from __future__ import annotations

import asyncio
import datetime as dt
import io
from pathlib import Path
from typing import Iterator

import httpx
import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.agents import email_agent as email_agent_module
from app.agents.interests_agent import InterestsAgent
from app.agents.orchestrator import OrchestratorAgent
from app.ai.router import HybridAIRouter
from app.main import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    db_file = tmp_path / "test_monitor.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("APP_ACCESS_PIN", "1234")
    monkeypatch.setenv("APP_SECRET_KEY", "test-secret-key-xyz")
    monkeypatch.setenv("WEBHOOK_TOKEN", "hook-secret-123")
    monkeypatch.setenv("DISABLE_SCHEDULER", "1")
    monkeypatch.setenv("AI_MODE", "hybrid")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    with TestClient(app) as tc:
        yield tc


def _auth_headers(client: TestClient, pin: str = "1234") -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"pin": pin})
    assert resp.status_code == 200
    token = resp.json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_public_health_and_server_page(client: TestClient) -> None:
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["ok"] is True

    r_home = client.get("/")
    assert r_home.status_code == 200
    assert "Monitor Pessoal Multi-Agente" in r_home.text


def test_auth_bearer_cookie_and_change_pin(client: TestClient) -> None:
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/auth/me").json()["authenticated"] is False

    bad = client.post("/api/auth/login", json={"pin": "0000"})
    assert bad.status_code == 401

    login = client.post("/api/auth/login", json={"pin": "1234"})
    assert login.status_code == 200
    data = login.json()
    assert data["ok"] is True
    assert data["using_default_pin"] is True
    token = data["token"]

    # Cookie foi setado no client e Bearer também funciona em cliente separado
    assert client.get("/api/auth/me").json()["authenticated"] is True
    assert client.get("/api/dashboard", headers={"Authorization": f"Bearer {token}"}).status_code == 200

    # Troca PIN
    ch = client.post(
        "/api/auth/change-pin",
        json={"current_pin": "1234", "new_pin": "9876"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ch.status_code == 200
    assert ch.json()["using_default_pin"] is False

    # Logout limpa cookie; novo PIN funciona e antigo falha
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"pin": "1234"}).status_code == 401
    assert client.post("/api/auth/login", json={"pin": "9876"}).status_code == 200


def test_whatsapp_webhook_tolerant_formats_noise_and_dedup(client: TestClient) -> None:
    # Sem token -> 401
    assert client.post("/api/webhooks/whatsapp", json={"sender": "A", "message": "Oi"}).status_code == 401

    # JSON válido com header X-Webhook-Token
    r1 = client.post(
        "/api/webhooks/whatsapp",
        headers={"X-Webhook-Token": "hook-secret-123"},
        json={"sender": "Chefe", "message": "Preciso do relatório urgente hoje!"},
    )
    assert r1.status_code == 200
    assert r1.json()["stored"] is True
    assert r1.json()["item"]["urgency"] == "alta"

    # JSON malformado do MacroDroid com quebra de linha crua dentro da string
    malformed_raw = '{"sender":"Ana","message":"Linha 1\nLinha 2 consegue confirmar?"}'
    r2 = client.post(
        "/api/webhooks/whatsapp",
        headers={"Authorization": "Bearer hook-secret-123", "Content-Type": "application/json"},
        content=malformed_raw.encode("utf-8"),
    )
    assert r2.status_code == 200
    assert r2.json()["stored"] is True
    assert "Linha 2" in r2.json()["item"]["message"]

    # Form-urlencoded via query token
    r3 = client.post(
        "/api/webhooks/whatsapp?token=hook-secret-123",
        data={"sender": "Grupo Dev", "group": "Python BR", "message": "Saiu release nova!"},
    )
    assert r3.status_code == 200
    assert r3.json()["stored"] is True

    # Ruído agregado Android deve ser filtrado
    r_noise = client.post(
        "/api/webhooks/whatsapp",
        headers={"X-Webhook-Token": "hook-secret-123"},
        json={"sender": "WhatsApp", "message": "5 novas mensagens de 2 conversas"},
    )
    assert r_noise.status_code == 200
    assert r_noise.json()["stored"] is False
    assert r_noise.json()["reason"] == "noise_filtered"

    # Duplicata recente deve ser ignorada
    r_dup = client.post(
        "/api/webhooks/whatsapp",
        headers={"X-Webhook-Token": "hook-secret-123"},
        json={"sender": "Chefe", "message": "Preciso do relatório urgente hoje!"},
    )
    assert r_dup.status_code == 200
    assert r_dup.json()["stored"] is False
    assert r_dup.json()["reason"] == "duplicate"

    headers = _auth_headers(client)
    listed = client.get("/api/whatsapp", headers=headers).json()["items"]
    assert len(listed) == 3

    item_id = listed[0]["id"]
    patched = client.patch(
        f"/api/whatsapp/{item_id}",
        headers=headers,
        json={"is_resolved": 1},
    )
    assert patched.status_code == 200
    assert patched.json()["item"]["is_resolved"] == 1


def test_finance_manual_import_budgets_and_score(client: TestClient) -> None:
    headers = _auth_headers(client)
    month = dt.date.today().strftime("%Y-%m")
    today_iso = dt.date.today().isoformat()

    # Receita e despesa manuais
    r_in = client.post(
        "/api/finance/transactions",
        headers=headers,
        json={"type": "income", "amount": 5000.0, "description": "Salário", "date": today_iso, "status": "paid"},
    )
    assert r_in.status_code == 201

    r_out = client.post(
        "/api/finance/transactions",
        headers=headers,
        json={"type": "expense", "amount": 900.0, "description": "Supermercado mensal", "category": "Alimentação", "date": today_iso, "status": "paid"},
    )
    assert r_out.status_code == 201

    # Import CSV + reimportação deduplicada
    csv_bytes = f"Data;Descrição;Valor\n{today_iso};Uber Centro;-45,00\n".encode("utf-8")
    imp1 = client.post(
        "/api/finance/import",
        headers=headers,
        files={"file": ("gastos.csv", csv_bytes, "text/csv")},
    )
    assert imp1.status_code == 200
    assert imp1.json()["imported"] == 1

    imp2 = client.post(
        "/api/finance/import",
        headers=headers,
        files={"file": ("gastos.csv", csv_bytes, "text/csv")},
    )
    assert imp2.status_code == 200
    assert imp2.json()["imported"] == 0
    assert imp2.json()["skipped_duplicates"] == 1

    # Import XLSX
    wb = Workbook()
    ws = wb.active
    ws.append(["Data", "Descrição", "Valor"])
    ws.append([today_iso, "Farmácia", -80.0])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    imp_xlsx = client.post(
        "/api/finance/import",
        headers=headers,
        files={"file": ("planilha.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert imp_xlsx.status_code == 200
    assert imp_xlsx.json()["imported"] == 1

    # Orçamento e resumo financeiro
    client.put("/api/finance/budgets", headers=headers, json={"category": "Alimentação", "monthly_limit": 800.0})
    summary = client.get(f"/api/finance/summary?month={month}", headers=headers).json()
    assert summary["income_paid"] == 5000.0
    assert summary["expense_paid"] == 1025.0
    assert summary["balance"] == 3975.0
    assert 0 <= summary["score"] <= 100
    alim = [c for c in summary["categories"] if c["category"] == "Alimentação"][0]
    assert alim["over_budget"] is True


def test_agenda_tasks_and_recurring_events(client: TestClient) -> None:
    headers = _auth_headers(client)
    today = dt.date.today()
    tomorrow = (today + dt.timedelta(days=1)).isoformat()

    t = client.post(
        "/api/tasks",
        headers=headers,
        json={"title": "Revisar projeto Flutter", "due_date": today.isoformat(), "priority": "alta"},
    )
    assert t.status_code == 201
    task_id = t.json()["item"]["id"]

    # Evento recorrente anual com data em ano passado mas mesmo mês/dia de amanhã
    past_year_date = f"{today.year - 5}-{tomorrow[5:]}"
    ev = client.post(
        "/api/events",
        headers=headers,
        json={
            "title": "Aniversário Importante",
            "event_date": past_year_date,
            "is_recurring_yearly": 1,
        },
    )
    assert ev.status_code == 201

    events_resp = client.get("/api/events", headers=headers).json()
    assert any(e["title"] == "Aniversário Importante" for e in events_resp["upcoming"])

    done = client.patch(f"/api/tasks/{task_id}", headers=headers, json={"status": "done"})
    assert done.status_code == 200
    assert done.json()["item"]["status"] == "done"


def test_interests_agent_rss_and_web_watch(client: TestClient) -> None:
    headers = _auth_headers(client)

    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>Dev Feed</title>
        <item>
          <title>Novidades do Python 3.14 e FastAPI</title>
          <link>https://exemplo.dev/python-fastapi</link>
          <description>Guia pratico de APIs rapidas</description>
          <pubDate>Wed, 02 Dec 2026 18:00:00 GMT</pubDate>
        </item>
      </channel>
    </rss>"""
    html_page = "<html><head><title>Agenda Tech</title></head><body><h1>Festival de Tecnologia 2026</h1><p>Palestras gratuitas de Flutter e IA.</p></body></html>"

    def handler(request: httpx.Request) -> httpx.Response:
        if "rss-teste" in str(request.url):
            return httpx.Response(200, text=rss_xml)
        return httpx.Response(200, text=html_page)

    # Desativa seeds e cria 2 fontes controladas
    sources = client.get("/api/interests/sources", headers=headers).json()["items"]
    for s in sources:
        client.patch(f"/api/interests/sources/{s['id']}", headers=headers, json={"enabled": 0})

    client.post(
        "/api/interests/sources",
        headers=headers,
        json={
            "name": "Feed Teste",
            "url": "https://mock.local/rss-teste",
            "source_type": "rss",
            "topic": "programacao",
            "keywords": "python,fastapi",
        },
    )
    client.post(
        "/api/interests/sources",
        headers=headers,
        json={
            "name": "Eventos Tech",
            "url": "https://mock.local/eventos",
            "source_type": "web_watch",
            "topic": "eventos",
            "keywords": "flutter,ia",
        },
    )

    async def _run_sync() -> dict:
        mock_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            return await InterestsAgent().execute(
                context={"http_client": mock_http, "skip_ai": True}
            )
        finally:
            await mock_http.aclose()

    report = asyncio.run(_run_sync())
    assert report["status"] == "ok"
    assert report["items_processed"] == 2

    items = client.get("/api/interests/items", headers=headers).json()["items"]
    assert len(items) == 2
    assert any("python" in i["matched_keywords"] for i in items)


def test_email_agent_creates_transaction_and_task(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers(client)
    monkeypatch.setenv("IMAP_USER", "usuario@gmail.com")
    monkeypatch.setenv("IMAP_PASSWORD", "senha-app-16-digitos")

    async def fake_fetch(**kwargs):
        return [
            {
                "uid": "501",
                "folder": "INBOX",
                "sender": "fatura@energia.com.br",
                "subject": "Boleto Energia Dezembro",
                "snippet": "Valor R$ 189,90 vencimento 20/12/2026",
                "body_preview": "Olá, segue boleto no valor de R$ 189,90 com vencimento 20/12/2026.",
                "received_at": "2026-12-02T14:00:00+00:00",
            }
        ]

    monkeypatch.setattr(email_agent_module, "fetch_recent_emails_async", fake_fetch)

    report = asyncio.run(email_agent_module.EmailAgent().execute(context={"skip_ai": True}))
    assert report["status"] == "ok"
    assert report["details"]["new_emails"] == 1
    assert report["details"]["financial_created"] == 1
    assert report["details"]["tasks_created"] == 1

    emails = client.get("/api/emails", headers=headers).json()["items"]
    assert len(emails) == 1
    assert emails[0]["has_financial_data"] == 1

    txs = client.get("/api/finance/transactions?status=pending", headers=headers).json()["items"]
    assert any(abs(t["amount"] - 189.90) < 0.01 and t["source"] == "email_auto" for t in txs)

    tasks = client.get("/api/tasks", headers=headers).json()["items"]
    assert any("Boleto Energia Dezembro" in t["title"] for t in tasks)


def test_orchestrator_hybrid_router_and_chat_fallback(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers(client)
    client.post(
        "/api/finance/transactions",
        headers=headers,
        json={"type": "income", "amount": 2500.0, "description": "Freela", "status": "paid"},
    )

    # Mock de IA offline -> cai para fallback determinístico sem falhar
    async def offline_ollama(*args, **kwargs):
        return None, "Ollama desligado"

    async def offline_gemini(*args, **kwargs):
        return None, "Sem chave"

    monkeypatch.setattr(HybridAIRouter, "_call_ollama", offline_ollama)
    monkeypatch.setattr(HybridAIRouter, "_call_gemini", offline_gemini)

    brief_resp = client.post("/api/briefing/generate", headers=headers)
    assert brief_resp.status_code == 200
    assert "Score" in brief_resp.json()["briefing"]["content_md"]

    chat_offline = client.post(
        "/api/assistant/chat",
        headers=headers,
        json={"message": "Como estão minhas finanças?"},
    )
    assert chat_offline.status_code == 200
    reply_off = chat_offline.json()["reply"]
    assert reply_off["ai_provider"] == "local-rules"
    assert reply_off["privacy_route"] == "private"
    assert "2500.00" in reply_off["content"]

    # Mock de IA online -> privado vai para Ollama e geral vai para Gemini
    async def mock_ollama(*args, **kwargs):
        return "Resposta privada via Ollama local.", None

    async def mock_gemini(*args, **kwargs):
        return "Destaques de programação via Gemini.", None

    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-test")
    monkeypatch.setattr(HybridAIRouter, "_call_ollama", mock_ollama)
    monkeypatch.setattr(HybridAIRouter, "_call_gemini", mock_gemini)

    priv_chat = client.post(
        "/api/assistant/chat",
        headers=headers,
        json={"message": "Tenho algum boleto no meu WhatsApp?"},
    ).json()["reply"]
    assert priv_chat["ai_provider"].startswith("ollama:")
    assert priv_chat["privacy_route"] == "private"

    gen_chat = client.post(
        "/api/assistant/chat",
        headers=headers,
        json={"message": "Quais novidades de tecnologia saíram?"},
    ).json()["reply"]
    assert gen_chat["ai_provider"].startswith("gemini:")
    assert gen_chat["privacy_route"] == "general"

    # Dashboard e System Status
    dash = client.get("/api/dashboard", headers=headers)
    assert dash.status_code == 200
    sys_status = client.get("/api/system/status", headers=headers)
    assert sys_status.status_code == 200
    assert sys_status.json()["webhook_configured"] is True

    # Run single orchestrator
    run_fin = asyncio.run(OrchestratorAgent().run_single("finance", context={"skip_ai": True}))
    assert run_fin["status"] == "ok"
