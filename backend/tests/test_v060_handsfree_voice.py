"""Testes da v0.6.0: Agente de Voz Contínuo, confirmação falada ('Sim'/'Cancela') e controle do app."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client_v06(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    db_file = tmp_path / "test_v06.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("APP_ACCESS_PIN", "1234")
    monkeypatch.setenv("PARTNER_DEFAULT_PIN", "1234")
    monkeypatch.setenv("APP_SECRET_KEY", "test-v06-secret")
    monkeypatch.setenv("DISABLE_SCHEDULER", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    with TestClient(app) as tc:
        yield tc


def _auth_headers(client: TestClient) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"user_slug": "adriel", "pin": "1234"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_voice_confirmation_flow_approve_and_reject(client_v06: TestClient) -> None:
    headers = _auth_headers(client_v06)

    # 1. Com require_confirmation=True, gasto falado cria proposta pendente e NÃO grava direto
    r1 = client_v06.post(
        "/api/assistant/voice-command",
        headers=headers,
        json={
            "text": "Gastei 60 reais na farmácia",
            "scope": "personal",
            "require_confirmation": True,
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["action"]["type"] == "propose_transaction"
    assert d1["action"]["params"]["awaiting_confirmation"] is True
    assert len(d1["proposals"]) == 1
    assert "sim" in d1["speak_text"].lower()

    txs_before = client_v06.get("/api/finance/transactions?scope=personal", headers=headers).json()["items"]
    assert all(t["amount"] != 60.0 for t in txs_before)

    # 2. Usuário confirma por voz ("Sim, pode confirmar") -> efetiva lançamento
    r_yes = client_v06.post(
        "/api/assistant/voice-command",
        headers=headers,
        json={"text": "Sim, pode confirmar", "scope": "personal", "require_confirmation": True},
    )
    assert r_yes.status_code == 200
    assert r_yes.json()["action"]["type"] == "approve_proposal"
    assert r_yes.json()["action"]["executed"] is True

    txs_after = client_v06.get("/api/finance/transactions?scope=personal", headers=headers).json()["items"]
    assert any(t["amount"] == 60.0 for t in txs_after)

    # 3. Outro gasto -> usuário diz "Cancela" -> rejeita proposta e nunca grava
    r2 = client_v06.post(
        "/api/assistant/voice-command",
        headers=headers,
        json={
            "text": "Gastei 120 reais em roupa",
            "scope": "personal",
            "require_confirmation": True,
        },
    )
    assert r2.status_code == 200
    assert len(r2.json()["proposals"]) == 1

    r_no = client_v06.post(
        "/api/assistant/voice-command",
        headers=headers,
        json={"text": "Cancela", "scope": "personal", "require_confirmation": True},
    )
    assert r_no.status_code == 200
    assert r_no.json()["action"]["type"] == "reject_proposal"

    txs_final = client_v06.get("/api/finance/transactions?scope=personal", headers=headers).json()["items"]
    assert all(t["amount"] != 120.0 for t in txs_final)


def test_voice_full_app_control_theme_tasks_goals_inbox_and_stop(
    client_v06: TestClient,
) -> None:
    headers = _auth_headers(client_v06)
    today_iso = dt.date.today().isoformat()

    # Cria tarefa e meta para operar por voz
    t_resp = client_v06.post(
        "/api/tasks",
        headers=headers,
        json={"title": "Lavar capacete da moto", "scope": "personal", "due_date": today_iso},
    )
    assert t_resp.status_code == 201
    task_id = t_resp.json()["item"]["id"]

    g_resp = client_v06.post(
        "/api/goals",
        headers=headers,
        json={"title": "Viagem Praia", "scope": "couple", "target_amount": 2000.0},
    )
    assert g_resp.status_code == 201
    goal_id = g_resp.json()["item"]["id"]

    # 1. Concluir tarefa por voz
    v_task = client_v06.post(
        "/api/assistant/voice-command",
        headers=headers,
        json={"text": "Concluir tarefa lavar capacete", "scope": "personal"},
    ).json()
    assert v_task["action"]["type"] == "complete_task"
    assert v_task["action"]["item"]["id"] == task_id
    assert v_task["action"]["item"]["status"] == "done"

    # 2. Aportar na meta com confirmação falada
    v_goal = client_v06.post(
        "/api/assistant/voice-command",
        headers=headers,
        json={
            "text": "Guardar 200 reais na meta viagem praia",
            "scope": "couple",
            "require_confirmation": True,
        },
    ).json()
    assert v_goal["action"]["type"] == "propose_goal_contribution"
    assert len(v_goal["proposals"]) == 1

    v_goal_ok = client_v06.post(
        "/api/assistant/voice-command",
        headers=headers,
        json={"text": "Confirma", "scope": "couple", "require_confirmation": True},
    ).json()
    assert v_goal_ok["action"]["type"] == "approve_proposal"
    assert v_goal_ok["action"]["item"]["id"] == goal_id
    assert v_goal_ok["action"]["item"]["current_amount"] == 200.0

    # 3. Trocar tema e paleta suave por voz
    v_dark = client_v06.post(
        "/api/assistant/voice-command",
        headers=headers,
        json={"text": "Ativar tema escuro", "scope": "personal"},
    ).json()
    assert v_dark["action"]["type"] == "set_theme"
    assert v_dark["action"]["params"]["theme_mode"] == "dark"

    v_pink = client_v06.post(
        "/api/assistant/voice-command",
        headers=headers,
        json={"text": "Mudar cor para rosa", "scope": "personal"},
    ).json()
    assert v_pink["action"]["type"] == "set_theme"
    assert v_pink["action"]["params"]["palette"] == "rosa"

    # 4. Ler mensagens pendentes
    v_inbox = client_v06.post(
        "/api/assistant/voice-command",
        headers=headers,
        json={"text": "Ler mensagens pendentes", "scope": "personal"},
    ).json()
    assert v_inbox["action"]["type"] == "read_inbox"
    assert v_inbox["action"]["route"] == "inbox"

    # 5. Encerrar modo contínuo por voz
    v_stop = client_v06.post(
        "/api/assistant/voice-command",
        headers=headers,
        json={"text": "Parar de ouvir", "scope": "personal"},
    ).json()
    assert v_stop["action"]["type"] == "stop_handsfree"
    assert v_stop["action"]["executed"] is True
