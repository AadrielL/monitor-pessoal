"""Rotas de Agenda: Tarefas e Datas/Eventos (suporta modo Pessoal e Casal)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ..agents.tasks_agent import build_agenda_snapshot
from ..db import get_db, utc_now_iso
from ..security import get_current_user
from ..services.analytics import agenda_scope_clause

router = APIRouter(prefix="/api", tags=["agenda"])


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    description: str = ""
    due_date: str | None = None
    due_time: str | None = None
    priority: str = Field(default="media", pattern="^(alta|media|baixa)$")
    category: str = "pessoal"
    scope: str = Field(default="personal", pattern="^(personal|couple)$")


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=180)
    description: str | None = None
    due_date: str | None = None
    due_time: str | None = None
    priority: str | None = Field(default=None, pattern="^(alta|media|baixa)$")
    category: str | None = None
    scope: str | None = Field(default=None, pattern="^(personal|couple)$")
    status: str | None = Field(default=None, pattern="^(todo|doing|done)$")


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    description: str = ""
    event_date: str = Field(min_length=10, max_length=10)
    event_time: str | None = None
    category: str = "pessoal"
    scope: str = Field(default="personal", pattern="^(personal|couple)$")
    remind_days_before: int = Field(default=1, ge=0, le=90)
    is_recurring_yearly: int = Field(default=0, ge=0, le=1)


class EventUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    event_date: str | None = None
    event_time: str | None = None
    category: str | None = None
    scope: str | None = Field(default=None, pattern="^(personal|couple)$")
    remind_days_before: int | None = Field(default=None, ge=0, le=90)
    is_recurring_yearly: int | None = Field(default=None, ge=0, le=1)


@router.get("/tasks")
def list_tasks(
    status_filter: str = "open",
    scope: str = "all",
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    scope_sql, scope_params = agenda_scope_clause(uid, scope, alias="t")

    with get_db() as conn:
        if status_filter == "done":
            rows = conn.execute(
                f"""
                SELECT t.*, COALESCE(u.nickname, 'Adriel') AS author_name
                FROM tasks t LEFT JOIN users u ON u.id = t.user_id
                WHERE ({scope_sql}) AND t.status = 'done'
                ORDER BY t.completed_at DESC, t.id DESC LIMIT 100
                """,
                scope_params,
            ).fetchall()
        elif status_filter == "all":
            rows = conn.execute(
                f"""
                SELECT t.*, COALESCE(u.nickname, 'Adriel') AS author_name
                FROM tasks t LEFT JOIN users u ON u.id = t.user_id
                WHERE ({scope_sql})
                ORDER BY CASE WHEN t.status = 'done' THEN 1 ELSE 0 END, t.due_date ASC, t.id DESC LIMIT 150
                """,
                scope_params,
            ).fetchall()
        else:
            rows = conn.execute(
                f"""
                SELECT t.*, COALESCE(u.nickname, 'Adriel') AS author_name
                FROM tasks t LEFT JOIN users u ON u.id = t.user_id
                WHERE ({scope_sql}) AND t.status != 'done'
                ORDER BY CASE WHEN t.due_date IS NULL THEN 1 ELSE 0 END,
                    t.due_date ASC,
                    CASE t.priority WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END,
                    t.id DESC
                """,
                scope_params,
            ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_task(
    body: TaskCreate,
    current_user: dict = Depends(get_current_user),
) -> dict:
    now = utc_now_iso()
    uid = int(current_user["id"])
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO tasks
                (user_id, scope, title, description, due_date, due_time, priority, category, status, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'todo', 'manual', ?)
            """,
            (
                uid,
                body.scope,
                body.title.strip(),
                body.description.strip()[:500],
                body.due_date[:10] if body.due_date else None,
                body.due_time[:5] if body.due_time else None,
                body.priority,
                body.category.strip()[:50] or "pessoal",
                now,
            ),
        )
        row = conn.execute(
            "SELECT t.*, COALESCE(u.nickname, 'Adriel') AS author_name FROM tasks t LEFT JOIN users u ON u.id = t.user_id WHERE t.id = ?",
            (cur.lastrowid,),
        ).fetchone()
    return {"item": dict(row)}


@router.patch("/tasks/{task_id}")
def update_task(
    task_id: int,
    body: TaskUpdate,
    _: dict = Depends(get_current_user),
) -> dict:
    fields: list[str] = []
    params: list[Any] = []
    for col in ("title", "description", "due_date", "due_time", "priority", "category", "scope"):
        val = getattr(body, col)
        if val is not None:
            fields.append(f"{col} = ?")
            params.append(val)

    if body.status is not None:
        fields.append("status = ?")
        params.append(body.status)
        fields.append("completed_at = ?")
        params.append(utc_now_iso() if body.status == "done" else None)

    if not fields:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nada para atualizar.")

    params.append(task_id)
    with get_db() as conn:
        cur = conn.execute(f"UPDATE tasks SET {', '.join(fields)} WHERE id = ?", params)
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tarefa não encontrada.")
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return {"item": dict(row)}


@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, _: dict = Depends(get_current_user)) -> dict:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tarefa não encontrada.")
    return {"ok": True}


@router.get("/events")
def list_events(
    scope: str = "all",
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    snap = build_agenda_snapshot(None, user_id=uid, scope=scope)
    scope_sql, scope_params = agenda_scope_clause(uid, scope, alias="e")
    with get_db() as conn:
        all_rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT e.*, COALESCE(u.nickname, 'Adriel') AS author_name
                FROM events e LEFT JOIN users u ON u.id = e.user_id
                WHERE ({scope_sql})
                ORDER BY e.event_date ASC, e.id DESC
                """,
                scope_params,
            ).fetchall()
        ]
    return {"items": all_rows, "upcoming": snap["upcoming_events"]}


@router.post("/events", status_code=status.HTTP_201_CREATED)
def create_event(
    body: EventCreate,
    current_user: dict = Depends(get_current_user),
) -> dict:
    now = utc_now_iso()
    uid = int(current_user["id"])
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO events
                (user_id, scope, title, description, event_date, event_time,
                 category, remind_days_before, is_recurring_yearly, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                body.scope,
                body.title.strip(),
                body.description.strip()[:500],
                body.event_date[:10],
                body.event_time[:5] if body.event_time else None,
                body.category.strip()[:50] or "pessoal",
                body.remind_days_before,
                body.is_recurring_yearly,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM events WHERE id = ?", (cur.lastrowid,)).fetchone()
    return {"item": dict(row)}


@router.patch("/events/{event_id}")
def update_event(
    event_id: int,
    body: EventUpdate,
    _: dict = Depends(get_current_user),
) -> dict:
    fields: list[str] = []
    params: list[Any] = []
    for col in ("title", "description", "event_date", "event_time", "category", "scope", "remind_days_before", "is_recurring_yearly"):
        val = getattr(body, col)
        if val is not None:
            fields.append(f"{col} = ?")
            params.append(val)

    if not fields:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nada para atualizar.")

    params.append(event_id)
    with get_db() as conn:
        cur = conn.execute(f"UPDATE events SET {', '.join(fields)} WHERE id = ?", params)
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evento não encontrado.")
        row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    return {"item": dict(row)}


@router.delete("/events/{event_id}")
def delete_event(event_id: int, _: dict = Depends(get_current_user)) -> dict:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evento não encontrado.")
    return {"ok": True}
