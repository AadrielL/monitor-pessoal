"""Rotas de Auditoria de Segurança e Inspeção da Persona Adaptativa da IA."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from ..ai.prompt_engine import build_adaptive_system_prompt
from ..db import get_db
from ..security import get_current_user
from ..security_audit import get_security_overview

router = APIRouter(tags=["security-and-persona"])


@router.get("/api/security/overview")
def security_overview(
    hours: int = 24,
    _: dict = Depends(get_current_user),
) -> dict[str, Any]:
    with get_db() as conn:
        overview = get_security_overview(conn, hours=hours)
    return {"ok": True, **overview}


@router.get("/api/security/logs")
def security_logs(
    severity: str = "all",
    event_type: str = "all",
    limit: int = 80,
    _: dict = Depends(get_current_user),
) -> dict[str, Any]:
    clauses: list[str] = ["1=1"]
    params: list[Any] = []

    if severity in {"info", "warning", "critical"}:
        clauses.append("severity = ?")
        params.append(severity)
    if event_type and event_type != "all":
        clauses.append("event_type = ?")
        params.append(event_type)

    params.append(min(250, max(1, int(limit))))
    where_sql = " AND ".join(clauses)

    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM security_audit_logs
            WHERE {where_sql}
            ORDER BY id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()

    items: list[dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        try:
            item["details"] = json.loads(item.get("details_json") or "{}")
        except json.JSONDecodeError:
            item["details"] = {}
        items.append(item)
    return {"items": items}


@router.get("/api/assistant/persona")
def get_assistant_persona(current_user: dict = Depends(get_current_user)) -> dict[str, Any]:
    uid = int(current_user["id"])
    eff_scope = str(current_user.get("default_scope") or "personal")
    with get_db() as conn:
        traits = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM user_persona_traits
                WHERE user_id = ?
                ORDER BY confidence DESC, updated_at DESC
                """,
                (uid,),
            ).fetchall()
        ]
        summaries = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM conversation_summaries
                WHERE user_id = ?
                ORDER BY id DESC
                LIMIT 10
                """,
                (uid,),
            ).fetchall()
        ]
        mem_cnt = conn.execute(
            "SELECT COUNT(*) FROM assistant_memories WHERE user_id = ? AND status = 'active'",
            (uid,),
        ).fetchone()[0]
        prompt_preview = build_adaptive_system_prompt(
            conn,
            current_user,
            scope=eff_scope,
            agent_role="copilot",
        )
    return {
        "ok": True,
        "traits": traits,
        "summaries": summaries,
        "active_memories_count": int(mem_cnt),
        "system_prompt_preview": prompt_preview,
    }


@router.delete("/api/assistant/persona/{trait_id}")
def delete_persona_trait(
    trait_id: int,
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM user_persona_traits WHERE id = ? AND user_id = ?",
            (trait_id, int(current_user["id"])),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Traço não encontrado.")
    return {"ok": True}
