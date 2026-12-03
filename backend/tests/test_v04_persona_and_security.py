"""Testes da v0.4.0: Auditoria de Segurança/Invasão, Persona Evolutiva, FTS5 e Prompt Adaptativo."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from app.ai.router import HybridAIRouter
from app.main import app


@pytest.fixture()
def client_v04(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    db_file = tmp_path / "test_v04.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("APP_ACCESS_PIN", "1234")
    monkeypatch.setenv("PARTNER_DEFAULT_PIN", "1234")
    monkeypatch.setenv("APP_SECRET_KEY", "test-v04-secret")
    monkeypatch.setenv("WEBHOOK_TOKEN", "hook-v04-token")
    monkeypatch.setenv("DISABLE_SCHEDULER", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    with TestClient(app) as tc:
        yield tc


def test_security_audit_logs_failed_logins_webhooks_and_intrusion_probes(
    client_v04: TestClient,
) -> None:
    # 1. Tentativa de login com PIN errado -> warning auth_login_failed
    bad_login = client_v04.post("/api/auth/login", json={"user_slug": "adriel", "pin": "9999"})
    assert bad_login.status_code == 401
    assert bad_login.headers.get("x-content-type-options") == "nosniff"
    assert bad_login.headers.get("x-frame-options") == "DENY"

    # 2. Tentativa de webhook com token inválido -> critical invalid_webhook_token
    bad_wh = client_v04.post(
        "/api/webhooks/bank-notification",
        headers={"X-Webhook-Token": "token-falso"},
        json={"package": "com.nu.production", "title": "Teste", "message": "Compra R$ 10,00"},
    )
    assert bad_wh.status_code == 401

    # 3. Sonda suspeita (/.env e SQLi na query) -> critical suspicious_probe
    probe1 = client_v04.get("/.env")
    assert probe1.status_code == 404
    probe2 = client_v04.get("/api/dashboard?q=union%20select%20pin_hash%20from%20users")
    assert probe2.status_code == 401

    # 4. Login legítimo consulta overview e logs de segurança
    good_login = client_v04.post("/api/auth/login", json={"user_slug": "adriel", "pin": "1234"})
    assert good_login.status_code == 200
    headers = {"Authorization": f"Bearer {good_login.json()['token']}"}

    ov = client_v04.get("/api/security/overview?hours=24", headers=headers)
    assert ov.status_code == 200
    body = ov.json()
    assert body["threat_level"] == "alerta"
    assert body["failed_logins_24h"] >= 1
    assert body["invalid_webhooks_24h"] >= 1
    assert body["suspicious_probes_24h"] >= 2
    assert len(body["recent_critical"]) >= 3

    logs_crit = client_v04.get("/api/security/logs?severity=critical", headers=headers).json()["items"]
    events = {row["event_type"] for row in logs_crit}
    assert "suspicious_probe" in events
    assert "invalid_webhook_token" in events

    logs_warn = client_v04.get("/api/security/logs?severity=warning", headers=headers).json()["items"]
    assert any(row["event_type"] == "auth_login_failed" for row in logs_warn)


def test_evolving_persona_fts5_context_and_prompt_preview(
    client_v04: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def offline(*args, **kwargs):
        return None, "offline"

    monkeypatch.setattr(HybridAIRouter, "_call_ollama", offline)
    monkeypatch.setattr(HybridAIRouter, "_call_gemini", offline)

    login_r = client_v04.post("/api/auth/login", json={"user_slug": "adriel", "pin": "1234"})
    headers = {"Authorization": f"Bearer {login_r.json()['token']}"}

    # Conversas ricas que evoluem a persona do usuário no SQLite
    client_v04.post(
        "/api/assistant/react",
        headers=headers,
        json={
            "message": "Hoje minha moto foi apreendida e prefiro respostas curtas e diretas",
            "scope": "personal",
        },
    )
    client_v04.post(
        "/api/assistant/react",
        headers=headers,
        json={
            "message": "Vamos organizar uma viagem em casal para o próximo ano",
            "scope": "couple",
        },
    )

    persona_resp = client_v04.get("/api/assistant/persona", headers=headers)
    assert persona_resp.status_code == 200
    pdata = persona_resp.json()
    keys = {t["trait_key"]: t for t in pdata["traits"]}
    assert "transporte_ativo" in keys
    assert "estilo_resposta" in keys
    assert "modo_preferido" in keys
    assert "Adriel" in pdata["system_prompt_preview"]
    assert "Fatos" in pdata["system_prompt_preview"] or "ANTI-ALUCINA" in pdata["system_prompt_preview"]

    # Remoção controlada de um traço aprendido
    del_id = keys["estilo_resposta"]["id"]
    del_resp = client_v04.delete(f"/api/assistant/persona/{del_id}", headers=headers)
    assert del_resp.status_code == 200
    after = client_v04.get("/api/assistant/persona", headers=headers).json()["traits"]
    assert all(t["id"] != del_id for t in after)
