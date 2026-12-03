"""Rotas dos Agentes, Chat IA do Assistente e Status/Configurações do Sistema."""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from ..agents.orchestrator import OrchestratorAgent
from ..agents.react_orchestrator import ReActOrchestrator
from ..ai.router import HybridAIRouter
from ..config import get_settings, resolve_db_path
from ..db import get_db, utc_now_iso
from ..security import get_current_user, verify_session
from ..services.cache import analytics_cache
from ..services.updates import check_for_updates
from ..version import APP_VERSION

router = APIRouter(prefix="/api", tags=["agents"])

AGENT_CATALOG = [
    {
        "name": "email",
        "display_name": "Agente de E-mail",
        "description": "Sincroniza IMAP, resume pendências e extrai boletos/Pix automaticamente.",
        "privacy": "private",
    },
    {
        "name": "whatsapp",
        "display_name": "Agente de WhatsApp",
        "description": "Classifica notificações recebidas do celular por urgência e resposta.",
        "privacy": "private",
    },
    {
        "name": "finance",
        "display_name": "Agente Financeiro",
        "description": "Calcula score de saúde financeira, orçamentos e contas a vencer.",
        "privacy": "private",
    },
    {
        "name": "tasks",
        "display_name": "Agente de Tarefas & Datas",
        "description": "Organiza tarefas de hoje, atrasos e datas/eventos recorrentes.",
        "privacy": "private",
    },
    {
        "name": "interests",
        "display_name": "Agente de Programações & Tech",
        "description": "Coleta feeds RSS e monitora sites de eventos e programação.",
        "privacy": "general",
    },
]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    scope: str = Field(default="all", pattern="^(personal|couple|all)$")


class SettingsUpdateRequest(BaseModel):
    ai_mode: str | None = Field(default=None, pattern="^(hybrid|ollama_only|gemini_only)$")
    ollama_model: str | None = None
    gemini_model: str | None = None
    allow_gemini_fallback_for_private: bool | None = None
    public_base_url: str | None = None


@router.get("/agents")
def list_agents(_: str = Depends(verify_session)) -> dict:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT a.*
            FROM agent_runs a
            INNER JOIN (
                SELECT agent_name, MAX(id) AS max_id
                FROM agent_runs
                GROUP BY agent_name
            ) latest ON a.id = latest.max_id
            """
        ).fetchall()
    last_by_name = {r["agent_name"]: dict(r) for r in rows}

    items = []
    for meta in AGENT_CATALOG:
        items.append({**meta, "last_run": last_by_name.get(meta["name"])})
    return {"items": items}


@router.get("/agents/runs")
def list_agent_runs(limit: int = 30, _: str = Depends(verify_session)) -> dict:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM agent_runs ORDER BY id DESC LIMIT ?",
            (min(100, max(1, limit)),),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/agents/run/{agent_name}")
async def run_agent(agent_name: str, _: str = Depends(verify_session)) -> dict:
    orchestrator = OrchestratorAgent()
    try:
        result = await orchestrator.run_single(agent_name)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"ok": True, "result": result}


@router.get("/assistant/chat")
def get_chat_history(
    limit: int = 40,
    current_user: dict = Depends(get_current_user),
) -> dict:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM chat_messages WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (int(current_user["id"]), min(100, max(1, limit))),
        ).fetchall()
    return {"items": [dict(r) for r in reversed(rows)]}


@router.post("/assistant/chat")
async def send_chat_message(
    body: ChatRequest,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
) -> dict:
    react = ReActOrchestrator()
    res = await react.run(
        text=body.message.strip(),
        user=current_user,
        scope=body.scope,
        background_tasks=background_tasks,
    )
    reply_obj = {
        "role": "assistant",
        "content": res["reply_text"],
        "ai_provider": res["ai_provider"],
        "privacy_route": res["privacy_route"],
        "model_tier": res.get("model_tier", "fast"),
        "latency_ms": res.get("latency_ms", 0),
        "thought_steps": res["thought_steps"],
        "alerts": res["alerts"],
        "proposals": res["proposals"],
        "aval": res["aval"],
    }
    return {
        "ok": True,
        "reply": reply_obj,
        "latency_ms": res.get("latency_ms", 0),
        "model_tier": res.get("model_tier", "fast"),
        "thought_steps": res["thought_steps"],
        "alerts": res["alerts"],
        "proposals": res["proposals"],
        "aval": res["aval"],
    }


@router.delete("/assistant/chat")
def clear_chat_history(current_user: dict = Depends(get_current_user)) -> dict:
    with get_db() as conn:
        conn.execute("DELETE FROM chat_messages WHERE user_id = ?", (int(current_user["id"]),))
    return {"ok": True}


@router.get("/system/status")
async def get_system_status(
    request: Request,
    _: str = Depends(verify_session),
) -> dict:
    settings = get_settings()
    ai_health = await HybridAIRouter().check_health()

    with get_db() as conn:
        counts = {
            "emails": conn.execute("SELECT COUNT(*) FROM emails").fetchone()[0],
            "whatsapp": conn.execute("SELECT COUNT(*) FROM whatsapp_notifications").fetchone()[0],
            "transactions": conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],
            "tasks": conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],
            "events": conn.execute("SELECT COUNT(*) FROM events").fetchone()[0],
            "interest_sources": conn.execute("SELECT COUNT(*) FROM interest_sources").fetchone()[0],
            "interest_items": conn.execute("SELECT COUNT(*) FROM interest_items").fetchone()[0],
        }

    base_url = settings.public_base_url or str(request.base_url).rstrip("/")
    return {
        "version": APP_VERSION,
        "ai": ai_health,
        "imap_configured": bool(settings.imap_user and settings.imap_password),
        "imap_host": settings.imap_host,
        "imap_user": settings.imap_user,
        "webhook_configured": bool(settings.webhook_token),
        "webhook_token": settings.webhook_token,
        "webhook_url": f"{base_url}/api/webhooks/whatsapp",
        "public_base_url": settings.public_base_url,
        "sync_interval_minutes": settings.sync_interval_minutes,
        "counts": counts,
    }


@router.get("/system/updates")
async def get_system_updates(
    client_version: str | None = None,
    abi: str | None = None,
    force: bool = False,
    _: str = Depends(verify_session),
) -> dict:
    return await check_for_updates(
        client_version=client_version,
        abi=abi,
        force=force,
    )


@router.get("/system/performance")
def get_system_performance(_: str = Depends(verify_session)) -> dict:
    settings = get_settings()
    db_file = resolve_db_path()
    db_size_mb = round(db_file.stat().st_size / (1024 * 1024), 3) if db_file.exists() else 0.0
    cutoff_iso = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=90)).isoformat(timespec="seconds")

    with get_db() as conn:
        chat_cnt = int(conn.execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0])
        sec_cnt = int(conn.execute("SELECT COUNT(*) FROM security_audit_logs").fetchone()[0])
        tx_cnt = int(conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0])
        lat_rows = conn.execute(
            """
            SELECT latency_ms FROM chat_messages
            WHERE role = 'assistant' AND latency_ms > 0
            ORDER BY id DESC LIMIT 30
            """
        ).fetchall()
        cold_chat = int(
            conn.execute("SELECT COUNT(*) FROM chat_messages WHERE created_at < ?", (cutoff_iso,)).fetchone()[0]
        )
        cold_sec = int(
            conn.execute("SELECT COUNT(*) FROM security_audit_logs WHERE created_at < ?", (cutoff_iso,)).fetchone()[0]
        )

    latencies = sorted(int(r["latency_ms"]) for r in lat_rows)
    avg_ms = round(sum(latencies) / len(latencies), 1) if latencies else 0.0
    p95_ms = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else 0

    return {
        "ok": True,
        "version": APP_VERSION,
        "db_size_mb": db_size_mb,
        "counts": {
            "chat_messages": chat_cnt,
            "security_audit_logs": sec_cnt,
            "transactions": tx_cnt,
        },
        "latency_stats": {
            "samples": len(latencies),
            "avg_ms": avg_ms,
            "p95_ms": p95_ms,
        },
        "cache": analytics_cache.stats(),
        "ollama_model": settings.ollama_model,
        "ollama_fast_model": settings.ollama_fast_model,
        "ollama_keep_alive": settings.ollama_keep_alive,
        "ollama_num_ctx": settings.ollama_num_ctx,
        "fast_deterministic_replies": settings.fast_deterministic_replies,
        "archive_candidates_90d": {
            "chat_messages": cold_chat,
            "security_audit_logs": cold_sec,
        },
    }


@router.patch("/system/settings")
def update_system_settings(
    body: SettingsUpdateRequest,
    _: str = Depends(verify_session),
) -> dict:
    now = utc_now_iso()
    updates: dict[str, str] = {}
    if body.ai_mode is not None:
        updates["ai_mode"] = body.ai_mode
    if body.ollama_model is not None and body.ollama_model.strip():
        updates["ollama_model"] = body.ollama_model.strip()
    if body.gemini_model is not None and body.gemini_model.strip():
        updates["gemini_model"] = body.gemini_model.strip()
    if body.allow_gemini_fallback_for_private is not None:
        updates["allow_gemini_fallback_for_private"] = (
            "true" if body.allow_gemini_fallback_for_private else "false"
        )
    if body.public_base_url is not None:
        updates["public_base_url"] = body.public_base_url.strip().rstrip("/")

    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nenhuma configuração enviada.")

    with get_db() as conn:
        for key, value in updates.items():
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, value, now),
            )
    return {"ok": True, "updated": updates}
