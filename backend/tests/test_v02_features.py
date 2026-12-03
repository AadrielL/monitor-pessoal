"""Testes da v0.2.0: Casal (Adriel & Ludmylla), Nubank, Sonhos, Dashboards e Voz."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from app.ai.router import HybridAIRouter
from app.main import app


@pytest.fixture()
def client_v02(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    db_file = tmp_path / "test_v02.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("APP_ACCESS_PIN", "1234")
    monkeypatch.setenv("PARTNER_DEFAULT_PIN", "1234")
    monkeypatch.setenv("APP_SECRET_KEY", "test-v02-secret")
    monkeypatch.setenv("WEBHOOK_TOKEN", "hook-v02-token")
    monkeypatch.setenv("DISABLE_SCHEDULER", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    with TestClient(app) as tc:
        yield tc


def _login_as(client: TestClient, user_slug: str, pin: str = "1234") -> dict[str, str]:
    r = client.post("/api/auth/login", json={"user_slug": user_slug, "pin": pin})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_profiles_adriel_ludmylla_onboarding_and_couple_isolation(client_v02: TestClient) -> None:
    profiles = client_v02.get("/api/auth/profiles").json()["items"]
    slugs = [p["slug"] for p in profiles]
    assert "adriel" in slugs
    assert "ludmylla" in slugs
    lud_meta = [p for p in profiles if p["slug"] == "ludmylla"][0]
    assert lud_meta["full_name"] == "Ludmylla Teixeira"

    adriel_h = _login_as(client_v02, "adriel")
    lud_h = _login_as(client_v02, "ludmylla")

    # Ludmylla completa onboarding com trabalho, estudos, rotina e 1o sonho
    onb = client_v02.post(
        "/api/users/onboarding",
        headers=lud_h,
        json={
            "nickname": "Ludmylla",
            "occupation": "Designer",
            "work_schedule": "09:00-18:00",
            "monthly_income_est": 3200.0,
            "is_student": 1,
            "study_course": "Arquitetura",
            "daily_routine": "Trabalho de dia, faculdade a noite",
            "default_scope": "couple",
            "share_finance_with_partner": 1,
            "first_goal_title": "Viagem de Férias",
            "first_goal_amount": 4000.0,
            "first_goal_scope": "couple",
        },
    )
    assert onb.status_code == 200
    assert onb.json()["user"]["onboarding_completed"] == 1
    assert onb.json()["created_goal"]["title"] == "Viagem de Férias"

    today_iso = dt.date.today().isoformat()
    # Adriel cria gasto pessoal e gasto do casal
    client_v02.post(
        "/api/finance/transactions",
        headers=adriel_h,
        json={"type": "expense", "amount": 50.0, "description": "Café Adriel", "date": today_iso, "scope": "personal"},
    )
    client_v02.post(
        "/api/finance/transactions",
        headers=lud_h,
        json={"type": "expense", "amount": 120.0, "description": "Jantar Namorados", "date": today_iso, "scope": "couple"},
    )

    # No modo personal da Ludmylla NÃO aparece gasto pessoal do Adriel
    lud_personal = client_v02.get("/api/finance/transactions?scope=personal", headers=lud_h).json()["items"]
    assert all(t["description"] != "Café Adriel" for t in lud_personal)

    # No modo couple aparecem os lançamentos compartilhados com autor
    couple_txs = client_v02.get("/api/finance/transactions?scope=couple", headers=lud_h).json()["items"]
    descs = {t["description"] for t in couple_txs}
    assert "Jantar Namorados" in descs
    assert "Café Adriel" in descs


def test_nubank_and_bank_notifications_accounting(client_v02: TestClient) -> None:
    wh_headers = {"X-Webhook-Token": "hook-v02-token"}

    # 1. Compra aprovada Nubank -> despesa
    r1 = client_v02.post(
        "/api/webhooks/bank-notification",
        headers=wh_headers,
        json={
            "package": "com.nu.production",
            "title": "Compra aprovada",
            "message": "Compra de R$ 45,90 aprovada em Padaria Central",
            "user_slug": "adriel",
            "scope": "personal",
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["stored"] is True
    assert d1["transaction"]["type"] == "expense"
    assert d1["transaction"]["amount"] == 45.90
    assert d1["transaction"]["source"] == "bank_notification"
    assert "Nubank" in d1["transaction"]["description"]

    # 2. Pix recebido -> receita (para Ludmylla no modo casal)
    r2 = client_v02.post(
        "/api/webhooks/bank-notification",
        headers=wh_headers,
        json={
            "package": "com.nu.production",
            "title": "Transferência recebida",
            "message": "Você recebeu uma transferência de R$ 300,00 de Cliente Design",
            "user_slug": "ludmylla",
            "scope": "couple",
        },
    )
    assert r2.status_code == 200
    assert r2.json()["stored"] is True
    assert r2.json()["transaction"]["type"] == "income"
    assert r2.json()["transaction"]["amount"] == 300.00

    # 3. Compra recusada -> ignorada
    r_rec = client_v02.post(
        "/api/webhooks/bank-notification",
        headers=wh_headers,
        json={
            "package": "com.nu.production",
            "title": "Compra recusada",
            "message": "Compra recusada em Uber no valor de R$ 29,00 por saldo insuficiente",
            "user_slug": "adriel",
        },
    )
    assert r_rec.json()["stored"] is False
    assert r_rec.json()["status"] == "ignored"

    # 4. Fatura fechou -> ignorada (evita duplicidade)
    r_fat = client_v02.post(
        "/api/webhooks/bank-notification",
        headers=wh_headers,
        json={
            "package": "com.nu.production",
            "title": "Fatura fechada",
            "message": "Sua fatura fechou no valor de R$ 1.250,00",
            "user_slug": "adriel",
        },
    )
    assert r_fat.json()["stored"] is False
    assert r_fat.json()["status"] == "ignored"

    # 5. Duplicata em < 2 minutos -> ignorada
    r_dup = client_v02.post(
        "/api/webhooks/bank-notification",
        headers=wh_headers,
        json={
            "package": "com.nu.production",
            "title": "Compra aprovada",
            "message": "Compra de R$ 45,90 aprovada em Padaria Central",
            "user_slug": "adriel",
        },
    )
    assert r_dup.json()["stored"] is False
    assert r_dup.json()["status"] == "duplicate"

    # Auditoria visível para o Adriel
    adriel_h = _login_as(client_v02, "adriel")
    logs = client_v02.get("/api/finance/bank-notifications", headers=adriel_h).json()["items"]
    assert len(logs) == 4


def test_goals_checkins_and_daily_weekly_monthly_dashboards(client_v02: TestClient) -> None:
    adriel_h = _login_as(client_v02, "adriel")
    today = dt.date.today()
    today_iso = today.isoformat()
    next_month_iso = (today + dt.timedelta(days=90)).isoformat()

    # Cria objetivo e registra aporte
    g = client_v02.post(
        "/api/goals",
        headers=adriel_h,
        json={
            "title": "Reserva de Emergência",
            "scope": "couple",
            "target_amount": 3000.0,
            "target_date": next_month_iso,
        },
    )
    assert g.status_code == 201
    goal_id = g.json()["item"]["id"]

    contrib = client_v02.post(
        f"/api/goals/{goal_id}/contribute",
        headers=adriel_h,
        json={"amount": 600.0, "note": "Aporte inicial", "create_transaction": True},
    )
    assert contrib.status_code == 200
    assert contrib.json()["item"]["current_amount"] == 600.0
    assert contrib.json()["item"]["progress_pct"] == 20.0
    assert contrib.json()["item"]["suggested_monthly_saving"] > 0

    # Check-in diário
    chk = client_v02.put(
        "/api/checkins",
        headers=adriel_h,
        json={"date": today_iso, "mood": "focado", "energy": 5, "highlights": "Finalizei sprint!"},
    )
    assert chk.status_code == 200
    assert chk.json()["item"]["mood"] == "focado"

    # Lançamento no dia
    client_v02.post(
        "/api/finance/transactions",
        headers=adriel_h,
        json={"type": "expense", "amount": 85.0, "description": "Almoço", "date": today_iso, "scope": "couple"},
    )

    # Dashboard Diário
    d_day = client_v02.get(
        f"/api/analytics/dashboard?period=daily&date={today_iso}&scope=couple",
        headers=adriel_h,
    ).json()
    assert d_day["period"] == "daily"
    assert d_day["checkin"]["mood"] == "focado"
    assert d_day["totals"]["expense"] >= 85.0

    # Dashboard Semanal (7 dias Seg-Dom)
    d_week = client_v02.get(
        f"/api/analytics/dashboard?period=weekly&date={today_iso}&scope=couple",
        headers=adriel_h,
    ).json()
    assert d_week["period"] == "weekly"
    assert len(d_week["days"]) == 7
    assert any(day["date"] == today_iso and day["expense"] >= 85.0 for day in d_week["days"])

    # Dashboard Mensal (histórico dia a dia)
    d_month = client_v02.get(
        f"/api/analytics/dashboard?period=monthly&date={today_iso}&scope=couple",
        headers=adriel_h,
    ).json()
    assert d_month["period"] == "monthly"
    assert any(h["date"] == today_iso for h in d_month["daily_history"])
    assert len(d_month["goals_summary"]) >= 1


def test_voice_assistant_navigation_actions_and_personalization(
    client_v02: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lud_h = _login_as(client_v02, "ludmylla")

    # 1. Navegação para dashboard semanal
    v1 = client_v02.post(
        "/api/assistant/voice-command",
        headers=lud_h,
        json={"text": "Abrir dashboard semanal", "scope": "personal"},
    ).json()
    assert v1["action"]["type"] == "navigate"
    assert v1["action"]["route"] == "dashboard"
    assert v1["action"]["params"]["period"] == "weekly"

    # 2. Trocar para modo casal
    v2 = client_v02.post(
        "/api/assistant/voice-command",
        headers=lud_h,
        json={"text": "Ativar modo casal", "scope": "personal"},
    ).json()
    assert v2["action"]["type"] == "switch_scope"
    assert v2["action"]["params"]["scope"] == "couple"

    # 3. Lançamento financeiro falado
    v3 = client_v02.post(
        "/api/assistant/voice-command",
        headers=lud_h,
        json={"text": "Gastei 42,50 no mercado pro casal", "scope": "personal"},
    ).json()
    assert v3["action"]["type"] == "create_transaction"
    assert v3["action"]["item"]["amount"] == 42.50
    assert v3["action"]["item"]["scope"] == "couple"

    # 4. Tarefa falada
    v4 = client_v02.post(
        "/api/assistant/voice-command",
        headers=lud_h,
        json={"text": "Anota tarefa estudar arquitetura amanhã", "scope": "personal"},
    ).json()
    assert v4["action"]["type"] == "create_task"

    # 5. Pergunta livre offline -> fallback chama Ludmylla pelo nome
    async def offline(*args, **kwargs):
        return None, "offline"

    monkeypatch.setattr(HybridAIRouter, "_call_ollama", offline)
    monkeypatch.setattr(HybridAIRouter, "_call_gemini", offline)

    v5 = client_v02.post(
        "/api/assistant/voice-command",
        headers=lud_h,
        json={"text": "Como está nossa semana financeira?", "scope": "couple"},
    ).json()
    assert v5["user_nickname"] == "Ludmylla"
    assert "Ludmylla" in v5["reply_text"]


def test_system_status_exposes_webhook_token_only_when_authenticated(client_v02: TestClient) -> None:
    unauth = client_v02.get("/api/system/status")
    assert unauth.status_code == 401

    adriel_h = _login_as(client_v02, "adriel")
    resp = client_v02.get("/api/system/status", headers=adriel_h)
    assert resp.status_code == 200
    body = resp.json()
    assert body["webhook_configured"] is True
    assert body["webhook_token"] == "hook-v02-token"
