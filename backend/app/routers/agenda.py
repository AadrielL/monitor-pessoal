"""Rotas de Agenda: Tarefas e Datas/Eventos importantes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ..agents.tasks_agent import build_agenda_snapshot
from ..db import get_db, utc_now_iso
from ..security import verify_session

router = APIRouter(prefix="/api", tags=["agenda"])


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    description: str = ""
    due_date: str | None = None
    due_time: str | None = None
    priority: str = Field(default="media", pattern="^(alta|media|baixa)$")
    category: str = "pessoal"


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=180)
    description: str | None = None
    due_date: str | None = None
    due_time: str | None = None
    priority: str | None = Field(default=None, pattern="^(alta|media|baixa)$")
    category: str | None = None
    status: str | None = Field(default=None, pattern="^(todo|doing|done)$")


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    description: str = ""
    event_date: str = Field(min_length=10, max_length=10)
    event_time: str | None = None
    category: str = "pessoal"
    remind_days_before: int = Field(default=1, ge=0, le=90)
    is_recurring_yearly: int = Field(default=0, ge=0, le=1)


class EventUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    event_date: str | None = None
    event_time: str | None = None
    category: str | None = None
    remind_days_before: int | None = Field(default=None, ge=0, le=90)
    is_recurring_yearly: int | None = Field(default=None, ge=0, le=1)


@router.get("/tasks")
def list_tasks(
    status_filter: str = "open",
    _: str = Depends(verify_session),
) -> dict:
    with get_db() as conn:
        if status_filter == "done":
            rows = conn.execute(
                "SELECT * FROM tasks WHERE status = 'done' ORDER BY completed_at DESC, id DESC LIMIT 100"
            ).fetchall()
        elif status_filter == "all":
            rows = conn.execute(
                "SELECT * FROM tasks ORDER BY CASE WHEN status = 'done' THEN 1 ELSE 0 END, due_date ASC, id DESC LIMIT 150"
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM tasks
                WHERE status != 'done'
                ORDER BY CASE WHEN due_date IS NULL THEN 1 ELSE 0 END,
                    due_date ASC,
                    CASE priority WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END,
                    id DESC
                """
            ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_task(body: TaskCreate, _: str = Depends(verify_session)) -> dict:
    now = utc_now_iso()
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO tasks
                (title, description, due_date, due_time, priority, category, status, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'todo', 'manual', ?)
            """,
            (
                body.title.strip(),
                body.description.strip()[:500],
                body.due_date[:10] if body.due_date else None,
                body.due_time[:5] if body.due_time else None,
                body.priority,
                body.category.strip()[:50] or "pessoal",
                now,
            ),
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
    return {"item": dict(row)}


@router.patch("/tasks/{task_id}")
def update_task(
    task_id: int,
    body: TaskUpdate,
    _: str = Depends(verify_session),
) -> dict:
    fields: list[str] = []
    params: list[Any] = []
    for col in ("title", "description", "due_date", "due_time", "priority", "category"):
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
def delete_task(task_id: int, _: str = Depends(verify_session)) -> dict:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tarefa não encontrada.")
    return {"ok": True}


@router.get("/events")
def list_events(_: str = Depends(verify_session)) -> dict:
    snap = build_agenda_snapshot(None)
    with get_db() as conn:
        all_rows = [dict(r) for r in conn.execute("SELECT * FROM events ORDER BY event_date ASC, id DESC").fetchall()]
    return {"items": all_rows, "upcoming": snap["upcoming_events"]}


@router.post("/events", status_code=status.HTTP_201_CREATED)
def create_event(body: EventCreate, _: str = Depends(verify_session)) -> dict:
    now = utc_now_iso()
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO events
                (title, description, event_date, event_time, category, remind_days_before, is_recurring_yearly, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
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
    _: str = Depends(verify_session),
) -> dict:
    fields: list[str] = []
    params: list[Any] = []
    for col in ("title", "description", "event_date", "event_time", "category", "remind_days_before", "is_recurring_yearly"):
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
def delete_event(event_id: int, _: str = Depends(verify_session)) -> dict:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evento não encontrado.")
    return {"ok": True}
