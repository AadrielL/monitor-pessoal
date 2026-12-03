"""Rotas do Painel Hoje e Dashboards Analíticos (Diário, Semanal e Mensal)."""

from __future__ import annotations

import datetime as dt
import json

from fastapi import APIRouter, Depends

from ..agents.finance_agent import compute_financial_health
from ..agents.orchestrator import OrchestratorAgent
from ..agents.tasks_agent import build_agenda_snapshot
from ..config import resolve_db_path
from ..db import get_db, get_db_write_epoch
from ..security import get_current_user
from ..services.analytics import _goal_enriched, agenda_scope_clause, build_charts_payload, build_period_dashboard
from ..services.cache import analytics_cache

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard")
def get_dashboard(
    scope: str | None = None,
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    effective_scope = (scope or current_user.get("default_scope") or "personal").lower().strip()
    if effective_scope not in {"personal", "couple", "all"}:
        effective_scope = "personal"

    goals_where, goals_params = agenda_scope_clause(uid, effective_scope)
    today = dt.date.today()

    with get_db() as conn:
        fin = compute_financial_health(conn, user_id=uid, scope=effective_scope)

        wa_pending = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM whatsapp_notifications
                WHERE user_id = ? AND is_resolved = 0
                ORDER BY CASE urgency WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END, id DESC
                LIMIT 6
                """,
                (uid,),
            ).fetchall()
        ]
        wa_counts = conn.execute(
            """
            SELECT
                COUNT(*) AS total_pending,
                COALESCE(SUM(CASE WHEN urgency = 'alta' THEN 1 ELSE 0 END), 0) AS high_count
            FROM whatsapp_notifications
            WHERE user_id = ? AND is_resolved = 0
            """,
            (uid,),
        ).fetchone()

        emails_unread = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, sender, subject, snippet, received_at, category, priority, is_read, has_financial_data
                FROM emails
                WHERE is_read = 0
                ORDER BY CASE priority WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END, id DESC
                LIMIT 6
                """
            ).fetchall()
        ]
        email_counts = conn.execute(
            """
            SELECT
                COUNT(*) AS unread_count,
                COALESCE(SUM(CASE WHEN has_financial_data = 1 THEN 1 ELSE 0 END), 0) AS financial_count
            FROM emails
            WHERE is_read = 0
            """
        ).fetchone()

        interests_unread_count = conn.execute(
            "SELECT COUNT(*) FROM interest_items WHERE is_read = 0"
        ).fetchone()[0]

        briefing_row = conn.execute(
            "SELECT * FROM briefings ORDER BY id DESC LIMIT 1"
        ).fetchone()

        agent_rows = conn.execute(
            """
            SELECT a.*
            FROM agent_runs a
            INNER JOIN (
                SELECT agent_name, MAX(id) AS max_id
                FROM agent_runs
                GROUP BY agent_name
            ) latest ON a.id = latest.max_id
            ORDER BY a.id DESC
            """
        ).fetchall()

        goal_rows = conn.execute(
            f"""
            SELECT * FROM goals
            WHERE ({goals_where}) AND status = 'active'
            ORDER BY id DESC
            LIMIT 4
            """,
            goals_params,
        ).fetchall()

        proposal_rows = conn.execute(
            """
            SELECT * FROM assistant_proposals
            WHERE user_id = ? AND status = 'pending'
            ORDER BY id DESC
            LIMIT 6
            """,
            (uid,),
        ).fetchall()

    pending_proposals: list[dict] = []
    for pr in proposal_rows:
        item = dict(pr)
        try:
            item["payload"] = json.loads(item.get("payload_json") or "{}")
        except json.JSONDecodeError:
            item["payload"] = {}
        pending_proposals.append(item)

    agenda = build_agenda_snapshot(None, user_id=uid, scope=effective_scope)
    priority_tasks = (agenda["overdue_tasks"] + agenda["today_tasks"] + agenda["upcoming_tasks"])[:6]

    return {
        "user": current_user,
        "scope": effective_scope,
        "finance": fin,
        "counts": {
            "whatsapp_pending": int(wa_counts["total_pending"]),
            "whatsapp_high": int(wa_counts["high_count"]),
            "emails_unread": int(email_counts["unread_count"]),
            "emails_financial": int(email_counts["financial_count"]),
            "tasks_today": len(agenda["today_tasks"]),
            "tasks_overdue": len(agenda["overdue_tasks"]),
            "events_upcoming": len(agenda["upcoming_events"]),
            "interests_unread": int(interests_unread_count),
            "bills_attention": fin["overdue_count"] + fin["due_7d_count"],
            "estimated_items": fin["estimated_count"],
            "pending_proposals": len(pending_proposals),
        },
        "recent_whatsapp": wa_pending,
        "recent_emails": emails_unread,
        "priority_tasks": priority_tasks,
        "upcoming_events": agenda["upcoming_events"][:6],
        "goals_highlight": [_goal_enriched(r, today) for r in goal_rows],
        "estimated_items": fin["estimated_items"],
        "pending_proposals": pending_proposals,
        "latest_briefing": dict(briefing_row) if briefing_row else None,
        "agent_statuses": [dict(r) for r in agent_rows],
    }


@router.get("/analytics/charts")
def get_analytics_charts(
    scope: str | None = None,
    date: str | None = None,
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    effective_scope = (scope or current_user.get("default_scope") or "personal").lower().strip()
    cache_key = (
        str(resolve_db_path()),
        get_db_write_epoch(),
        "charts",
        uid,
        effective_scope,
        (date or dt.date.today().isoformat())[:10],
    )
    cached = analytics_cache.get(cache_key)
    if cached is not None:
        return cached
    with get_db() as conn:
        payload = build_charts_payload(
            conn,
            user_id=uid,
            scope=effective_scope,
            ref_date_str=date,
        )
    analytics_cache.set(cache_key, payload)
    return payload


@router.get("/analytics/dashboard")
def get_period_dashboard(
    period: str = "daily",
    date: str | None = None,
    scope: str | None = None,
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    effective_scope = (scope or current_user.get("default_scope") or "personal").lower().strip()
    cache_key = (
        str(resolve_db_path()),
        get_db_write_epoch(),
        "period_dashboard",
        uid,
        effective_scope,
        period,
        (date or dt.date.today().isoformat())[:10],
    )
    data = analytics_cache.get(cache_key)
    if data is None:
        with get_db() as conn:
            data = build_period_dashboard(
                conn,
                user_id=uid,
                scope=effective_scope,
                period=period,
                ref_date_str=date,
            )
        analytics_cache.set(cache_key, data)
    data["user"] = {
        "id": uid,
        "slug": current_user["slug"],
        "nickname": current_user["nickname"],
        "full_name": current_user["full_name"],
    }
    return data


@router.post("/briefing/generate")
async def generate_briefing(_: dict = Depends(get_current_user)) -> dict:
    orchestrator = OrchestratorAgent()
    briefing = await orchestrator.generate_briefing()
    return {"ok": True, "briefing": briefing}
