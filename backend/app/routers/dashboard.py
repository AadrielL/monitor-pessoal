"""Rotas do Painel Hoje (Dashboard consolidado e Briefing Diário)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ..agents.finance_agent import compute_financial_health
from ..agents.orchestrator import OrchestratorAgent
from ..agents.tasks_agent import build_agenda_snapshot
from ..db import get_db
from ..security import verify_session

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard")
def get_dashboard(_: str = Depends(verify_session)) -> dict:
    with get_db() as conn:
        fin = compute_financial_health(conn)

        wa_pending = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM whatsapp_notifications
                WHERE is_resolved = 0
                ORDER BY CASE urgency WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END, id DESC
                LIMIT 6
                """
            ).fetchall()
        ]
        wa_counts = conn.execute(
            """
            SELECT
                COUNT(*) AS total_pending,
                COALESCE(SUM(CASE WHEN urgency = 'alta' THEN 1 ELSE 0 END), 0) AS high_count
            FROM whatsapp_notifications
            WHERE is_resolved = 0
            """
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

    agenda = build_agenda_snapshot(None)
    priority_tasks = (agenda["overdue_tasks"] + agenda["today_tasks"] + agenda["upcoming_tasks"])[:6]

    return {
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
        },
        "recent_whatsapp": wa_pending,
        "recent_emails": emails_unread,
        "priority_tasks": priority_tasks,
        "upcoming_events": agenda["upcoming_events"][:6],
        "latest_briefing": dict(briefing_row) if briefing_row else None,
        "agent_statuses": [dict(r) for r in agent_rows],
    }


@router.post("/briefing/generate")
async def generate_briefing(_: str = Depends(verify_session)) -> dict:
    orchestrator = OrchestratorAgent()
    briefing = await orchestrator.generate_briefing()
    return {"ok": True, "briefing": briefing}
