"""Testes da v0.3.0: Copiloto ReAct, Débitos Estimados Amarelos, Aprovação Humana, Aval e Gráficos."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from app.ai.router import HybridAIRouter
from app.main import app


@pytest.fixture()
def client_v03(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    db_file = tmp_path / "test_v03.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("APP_ACCESS_PIN", "1234")
    monkeypatch.setenv("PARTNER_DEFAULT_PIN", "1234")
    monkeypatch.setenv("APP_SECRET_KEY", "test-v03-secret")
    monkeypatch.setenv("WEBHOOK_TOKEN", "hook-v03-token")
    monkeypatch.setenv("DISABLE_SCHEDULER", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    with TestClient(app) as tc:
        yield tc


def _login(client: TestClient, slug: str = "adriel") -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"user_slug": slug, "pin": "1234"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_impounded_moto_estimated_flow_aval_and_resolution(
    client_v03: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def offline(*args, **kwargs):
        return None, "offline"

    monkeypatch.setattr(HybridAIRouter, "_call_ollama", offline)
    monkeypatch.setattr(HybridAIRouter, "_call_gemini", offline)

    headers = _login(client_v03, "adriel")
    today_iso = dt.date.today().isoformat()

    # Renda base do mês
    client_v03.post(
        "/api/finance/transactions",
        headers=headers,
        json={
            "type": "income",
            "amount": 2500.0,
            "description": "Salário mensal",
            "date": today_iso,
            "status": "paid",
        },
    )

    # 1. Usuário relata que a moto foi apreendida e ainda não sabe o valor -> cria PROPOSTA (não grava direto!)
    r_moto = client_v03.post(
        "/api/assistant/react",
        headers=headers,
        json={
            "message": "Hoje minha moto foi apreendida e tenho mais um débito pra pagar, ainda não sei o valor",
            "scope": "personal",
        },
    )
    assert r_moto.status_code == 200
    d1 = r_moto.json()
    assert len(d1["thought_steps"]) >= 2
    assert len(d1["proposals"]) >= 1
    tx_prop = [p for p in d1["proposals"] if p["action_type"] == "create_transaction"][0]
    assert tx_prop["payload"]["is_estimated"] is True
    assert tx_prop["status"] == "pending"

    # Nenhuma transação estimada gravada antes de confirmar
    before_est = client_v03.get("/api/finance/estimated?scope=personal", headers=headers).json()
    assert before_est["count"] == 0

    # Memória episódica criada
    mems = client_v03.get("/api/assistant/memories", headers=headers).json()["items"]
    assert len(mems) >= 1

    # 2. Usuário aprova a proposta mantendo como estimativa amarela
    approved = client_v03.post(
        f"/api/assistant/proposals/{tx_prop['id']}/approve",
        headers=headers,
        json={"is_estimated": True},
    )
    assert approved.status_code == 200
    tx_id = approved.json()["item"]["id"]

    est_list = client_v03.get("/api/finance/estimated?scope=personal", headers=headers).json()
    assert est_list["count"] == 1
    assert est_list["items"][0]["id"] == tx_id
    assert est_list["items"][0]["is_estimated"] == 1

    fin_sum = client_v03.get("/api/finance/summary?scope=personal", headers=headers).json()
    assert fin_sum["estimated_count"] == 1
    assert fin_sum["projected_balance"] < fin_sum["balance"]

    # 3. Usuário pede um Aval Financeiro ("posso gastar 300 reais?") -> alerta em amarelo sobre a moto!
    r_aval = client_v03.post(
        "/api/assistant/react",
        headers=headers,
        json={
            "message": "Me dá um aval financeiro, posso gastar 300 reais?",
            "scope": "personal",
        },
    )
    assert r_aval.status_code == 200
    d_aval = r_aval.json()
    assert d_aval["aval"]["verdict"] in {"amarelo", "vermelho"}
    assert d_aval["aval"]["estimated_count"] == 1
    assert any(a["tx_id"] == tx_id for a in d_aval["alerts"])
    assert "valor real" in d_aval["reply_text"].lower() or "estimad" in d_aval["reply_text"].lower()

    # 4. Usuário informa o valor real da moto ("o valor da moto ficou 780 reais") -> proposta de atualização
    r_upd = client_v03.post(
        "/api/assistant/react",
        headers=headers,
        json={
            "message": "O valor da moto ficou em 780 reais",
            "scope": "personal",
        },
    )
    assert r_upd.status_code == 200
    upd_prop = [p for p in r_upd.json()["proposals"] if p["action_type"] == "resolve_estimate"][0]
    assert upd_prop["payload"]["amount"] == 780.0

    # Antes de confirmar a atualização, continua estimado
    assert client_v03.get("/api/finance/estimated?scope=personal", headers=headers).json()["count"] == 1

    # Confirma atualização -> vira valor real e zera pendências estimadas
    res_app = client_v03.post(
        f"/api/assistant/proposals/{upd_prop['id']}/approve",
        headers=headers,
        json={"amount": 780.0},
    )
    assert res_app.status_code == 200
    assert res_app.json()["item"]["is_estimated"] == 0
    assert res_app.json()["item"]["amount"] == 780.0
    assert client_v03.get("/api/finance/estimated?scope=personal", headers=headers).json()["count"] == 0


def test_reject_proposal_never_mutates_and_charts_endpoint_works(
    client_v03: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def offline(*args, **kwargs):
        return None, "offline"

    monkeypatch.setattr(HybridAIRouter, "_call_ollama", offline)
    monkeypatch.setattr(HybridAIRouter, "_call_gemini", offline)

    headers = _login(client_v03, "adriel")
    today_iso = dt.date.today().isoformat()

    # Dados para gráficos
    client_v03.post(
        "/api/finance/transactions",
        headers=headers,
        json={"type": "income", "amount": 3200.0, "description": "Renda", "date": today_iso, "status": "paid"},
    )
    client_v03.post(
        "/api/finance/transactions",
        headers=headers,
        json={"type": "expense", "amount": 250.0, "description": "Mercado", "category": "Alimentação", "date": today_iso, "status": "paid"},
    )

    # Recusa proposta
    r = client_v03.post(
        "/api/assistant/react",
        headers=headers,
        json={"message": "Tenho um conserto pra pagar mas não sei o valor", "scope": "personal"},
    )
    prop = [p for p in r.json()["proposals"] if p["action_type"] == "create_transaction"][0]
    rej = client_v03.post(f"/api/assistant/proposals/{prop['id']}/reject", headers=headers)
    assert rej.status_code == 200
    assert rej.json()["proposal"]["status"] == "rejected"
    assert client_v03.get("/api/finance/estimated?scope=personal", headers=headers).json()["count"] == 0

    # Gráficos analíticos
    charts = client_v03.get("/api/analytics/charts?scope=personal", headers=headers)
    assert charts.status_code == 200
    body = charts.json()
    assert len(body["monthly_trend"]) == 6
    assert len(body["daily_cumulative"]) >= 1
    assert any(c["category"] == "Alimentação" and c["spent"] == 250.0 for c in body["category_breakdown"])
    assert body["commitment_breakdown"]["income"] == 3200.0
    assert body["commitment_breakdown"]["paid_expense"] == 250.0
