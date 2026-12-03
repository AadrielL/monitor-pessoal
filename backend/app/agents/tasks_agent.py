"""Agente de Tarefas e Datas: prioriza pendências de hoje e eventos próximos."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from ..ai.router import HybridAIRouter
from ..db import get_db
from .base import BaseAgent


def _next_occurrence(event_date_iso: str, is_recurring_yearly: int, today: dt.date) -> dt.date | None:
    try:
        base_date = dt.date.fromisoformat(event_date_iso[:10])
    except ValueError:
        return None
    if not is_recurring_yearly:
        return base_date

    for year in (today.year, today.year + 1):
        try:
            candidate = dt.date(year, base_date.month, base_date.day)
        except ValueError:
            # 29/02 em ano não bissexto -> 28/02
            candidate = dt.date(year, 2, 28)
        if candidate >= today:
            return candidate
    return base_date


def build_agenda_snapshot(
    db_path: str | Path | None = None,
    user_id: int | None = None,
    scope: str = "all",
) -> dict[str, Any]:
    today = dt.date.today()
    today_iso = today.isoformat()
    next_7_iso = (today + dt.timedelta(days=7)).isoformat()

    s = (scope or "all").lower().strip()
    if s == "personal" and user_id is not None:
        where_sql = "user_id = ? AND scope = 'personal'"
        where_params: list[Any] = [user_id]
    elif s == "couple":
        where_sql = "scope = 'couple'"
        where_params = []
    else:
        where_sql = "1=1"
        where_params = []

    with get_db(db_path) as conn:
        task_rows = conn.execute(
            f"""
            SELECT * FROM tasks
            WHERE ({where_sql}) AND status != 'done'
            ORDER BY
                CASE WHEN due_date IS NULL THEN 1 ELSE 0 END,
                due_date ASC,
                CASE priority WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END,
                id DESC
            """,
            where_params,
        ).fetchall()
        event_rows = conn.execute(
            f"SELECT * FROM events WHERE ({where_sql}) ORDER BY event_date ASC",
            where_params,
        ).fetchall()

    overdue_tasks: list[dict[str, Any]] = []
    today_tasks: list[dict[str, Any]] = []
    upcoming_tasks: list[dict[str, Any]] = []
    nodate_tasks: list[dict[str, Any]] = []

    for row in task_rows:
        item = dict(row)
        due = item.get("due_date")
        if not due:
            nodate_tasks.append(item)
        elif due < today_iso:
            overdue_tasks.append(item)
        elif due == today_iso:
            today_tasks.append(item)
        elif due <= next_7_iso:
            upcoming_tasks.append(item)

    upcoming_events: list[dict[str, Any]] = []
    for row in event_rows:
        item = dict(row)
        occ = _next_occurrence(item["event_date"], int(item.get("is_recurring_yearly", 0)), today)
        if occ is None:
            continue
        days_left = (occ - today).days
        if 0 <= days_left <= 14:
            item["next_occurrence"] = occ.isoformat()
            item["days_left"] = days_left
            upcoming_events.append(item)

    upcoming_events.sort(key=lambda e: (e["days_left"], e.get("event_time") or ""))

    return {
        "today": today_iso,
        "overdue_tasks": overdue_tasks,
        "today_tasks": today_tasks,
        "upcoming_tasks": upcoming_tasks,
        "nodate_tasks": nodate_tasks,
        "upcoming_events": upcoming_events,
    }


class TasksCalendarAgent(BaseAgent):
    name = "tasks"
    display_name = "Agente de Tarefas & Datas"
    description = "Prioriza tarefas do dia, atrasos e datas/eventos importantes próximos."
    privacy = "private"

    async def run(
        self,
        db_path: str | Path | None,
        ai_router: HybridAIRouter,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        snap = build_agenda_snapshot(db_path)
        n_over = len(snap["overdue_tasks"])
        n_today = len(snap["today_tasks"])
        n_up = len(snap["upcoming_tasks"])
        n_ev = len(snap["upcoming_events"])

        focus_titles = [
            t["title"] for t in (snap["overdue_tasks"] + snap["today_tasks"])[:4]
        ]
        summary = (
            f"Hoje: {n_today} tarefa(s) | Atrasadas: {n_over} | "
            f"Próx. 7 dias: {n_up} | Eventos em 14 dias: {n_ev}."
        )
        if focus_titles:
            summary += " Foco: " + "; ".join(focus_titles)

        return {
            "status": "ok",
            "ai_provider": "local-rules",
            "items_processed": n_over + n_today + n_up + n_ev,
            "summary": summary,
            "details": {
                "overdue_count": n_over,
                "today_count": n_today,
                "upcoming_tasks_count": n_up,
                "upcoming_events_count": n_ev,
                "focus_titles": focus_titles,
            },
        }
