"""Rotas de Objetivos, Sonhos (pessoais e do casal) e Check-ins Diários."""

from __future__ import annotations

import datetime as dt
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ..db import get_db, utc_now_iso
from ..security import get_current_user
from ..services.analytics import _goal_enriched, agenda_scope_clause

router = APIRouter(prefix="/api", tags=["goals"])


class GoalCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = ""
    category: str = Field(default="sonho", max_length=60)
    scope: str = Field(default="couple", pattern="^(personal|couple)$")
    target_amount: float = Field(default=0.0, ge=0)
    current_amount: float = Field(default=0.0, ge=0)
    target_date: str | None = None
    priority: str = Field(default="media", pattern="^(alta|media|baixa)$")


class GoalUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    category: str | None = None
    scope: str | None = Field(default=None, pattern="^(personal|couple)$")
    target_amount: float | None = Field(default=None, ge=0)
    current_amount: float | None = Field(default=None, ge=0)
    target_date: str | None = None
    priority: str | None = Field(default=None, pattern="^(alta|media|baixa)$")
    status: str | None = Field(default=None, pattern="^(active|completed|paused)$")


class GoalContributeRequest(BaseModel):
    amount: float = Field(gt=0)
    note: str = ""
    date: str | None = None
    create_transaction: bool = False


class CheckinUpsertRequest(BaseModel):
    date: str | None = None
    mood: str = Field(default="bem", max_length=40)
    energy: int = Field(default=3, ge=1, le=5)
    highlights: str = ""
    essential_notes: str = ""


@router.get("/goals")
def list_goals(
    scope: str = "all",
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    where_sql, params = agenda_scope_clause(uid, scope, alias="g")
    today = dt.date.today()

    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT g.*, COALESCE(u.nickname, 'Adriel') AS author_name
            FROM goals g
            LEFT JOIN users u ON u.id = g.user_id
            WHERE ({where_sql})
            ORDER BY CASE g.status WHEN 'active' THEN 0 WHEN 'paused' THEN 1 ELSE 2 END, g.id DESC
            """,
            params,
        ).fetchall()

        items: list[dict[str, Any]] = []
        for row in rows:
            enriched = _goal_enriched(row, today)
            contribs = [
                dict(c)
                for c in conn.execute(
                    """
                    SELECT c.*, COALESCE(u.nickname, 'Adriel') AS author_name
                    FROM goal_contributions c
                    LEFT JOIN users u ON u.id = c.user_id
                    WHERE c.goal_id = ?
                    ORDER BY c.date DESC, c.id DESC
                    LIMIT 5
                    """,
                    (row["id"],),
                ).fetchall()
            ]
            enriched["recent_contributions"] = contribs
            items.append(enriched)

    return {"items": items}


@router.post("/goals", status_code=status.HTTP_201_CREATED)
def create_goal(
    body: GoalCreate,
    current_user: dict = Depends(get_current_user),
) -> dict:
    now = utc_now_iso()
    uid = int(current_user["id"])
    today = dt.date.today()
    goal_status = "completed" if body.target_amount > 0 and body.current_amount >= body.target_amount else "active"

    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO goals
                (user_id, scope, title, description, category, target_amount, current_amount,
                 target_date, priority, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                body.scope,
                body.title.strip(),
                body.description.strip()[:500],
                body.category.strip()[:60] or "sonho",
                round(body.target_amount, 2),
                round(body.current_amount, 2),
                body.target_date[:10] if body.target_date else None,
                body.priority,
                goal_status,
                now,
                now,
            ),
        )
        row = conn.execute(
            """
            SELECT g.*, COALESCE(u.nickname, 'Adriel') AS author_name
            FROM goals g LEFT JOIN users u ON u.id = g.user_id
            WHERE g.id = ?
            """,
            (cur.lastrowid,),
        ).fetchone()
    return {"item": _goal_enriched(row, today)}


@router.patch("/goals/{goal_id}")
def update_goal(
    goal_id: int,
    body: GoalUpdate,
    _: dict = Depends(get_current_user),
) -> dict:
    fields: list[str] = []
    params: list[Any] = []
    for col in ("title", "description", "category", "scope", "target_date", "priority", "status"):
        val = getattr(body, col)
        if val is not None:
            fields.append(f"{col} = ?")
            params.append(val.strip() if isinstance(val, str) else val)
    if body.target_amount is not None:
        fields.append("target_amount = ?")
        params.append(round(body.target_amount, 2))
    if body.current_amount is not None:
        fields.append("current_amount = ?")
        params.append(round(body.current_amount, 2))

    if not fields:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nada para atualizar.")

    fields.append("updated_at = ?")
    params.append(utc_now_iso())
    params.append(goal_id)

    with get_db() as conn:
        cur = conn.execute(f"UPDATE goals SET {', '.join(fields)} WHERE id = ?", params)
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Objetivo não encontrado.")
        row = conn.execute(
            """
            SELECT g.*, COALESCE(u.nickname, 'Adriel') AS author_name
            FROM goals g LEFT JOIN users u ON u.id = g.user_id
            WHERE g.id = ?
            """,
            (goal_id,),
        ).fetchone()
    return {"item": _goal_enriched(row, dt.date.today())}


@router.delete("/goals/{goal_id}")
def delete_goal(goal_id: int, _: dict = Depends(get_current_user)) -> dict:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Objetivo não encontrado.")
    return {"ok": True}


@router.post("/goals/{goal_id}/contribute")
def contribute_goal(
    goal_id: int,
    body: GoalContributeRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    now = utc_now_iso()
    contrib_date = (body.date or dt.date.today().isoformat())[:10]
    amt = round(body.amount, 2)

    with get_db() as conn:
        goal_row = conn.execute("SELECT * FROM goals WHERE id = ?", (goal_id,)).fetchone()
        if not goal_row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Objetivo não encontrado.")

        conn.execute(
            """
            INSERT INTO goal_contributions (goal_id, user_id, amount, note, date, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (goal_id, uid, amt, body.note.strip()[:200], contrib_date, now),
        )
        new_curr = round(float(goal_row["current_amount"]) + amt, 2)
        target = float(goal_row["target_amount"])
        new_status = "completed" if target > 0 and new_curr >= target else str(goal_row["status"])

        conn.execute(
            "UPDATE goals SET current_amount = ?, status = ?, updated_at = ? WHERE id = ?",
            (new_curr, new_status, now, goal_id),
        )

        if body.create_transaction:
            conn.execute(
                """
                INSERT INTO transactions
                    (user_id, scope, type, amount, description, category, date, status, source, notes, created_at)
                VALUES (?, ?, 'expense', ?, ?, 'Objetivos & Sonhos', ?, 'paid', 'goal_contrib', ?, ?)
                """,
                (
                    uid,
                    goal_row["scope"],
                    amt,
                    f"Aporte: {goal_row['title']}"[:150],
                    contrib_date,
                    body.note.strip()[:200],
                    now,
                ),
            )

        updated_row = conn.execute(
            """
            SELECT g.*, COALESCE(u.nickname, 'Adriel') AS author_name
            FROM goals g LEFT JOIN users u ON u.id = g.user_id
            WHERE g.id = ?
            """,
            (goal_id,),
        ).fetchone()
    return {"ok": True, "item": _goal_enriched(updated_row, dt.date.today())}


@router.get("/checkins")
def list_checkins(
    date: str | None = None,
    days: int = 14,
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    with get_db() as conn:
        if date:
            row = conn.execute(
                "SELECT * FROM daily_checkins WHERE user_id = ? AND date = ?",
                (uid, date[:10]),
            ).fetchone()
            return {"item": dict(row) if row else None}
        rows = conn.execute(
            "SELECT * FROM daily_checkins WHERE user_id = ? ORDER BY date DESC LIMIT ?",
            (uid, min(90, max(1, days))),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.put("/checkins")
def upsert_checkin(
    body: CheckinUpsertRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    c_date = (body.date or dt.date.today().isoformat())[:10]
    now = utc_now_iso()

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO daily_checkins
                (user_id, date, mood, energy, highlights, essential_notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, date) DO UPDATE SET
                mood = excluded.mood,
                energy = excluded.energy,
                highlights = excluded.highlights,
                essential_notes = excluded.essential_notes,
                updated_at = excluded.updated_at
            """,
            (
                uid,
                c_date,
                body.mood.strip()[:40],
                body.energy,
                body.highlights.strip()[:500],
                body.essential_notes.strip()[:1000],
                now,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM daily_checkins WHERE user_id = ? AND date = ?",
            (uid, c_date),
        ).fetchone()
    return {"ok": True, "item": dict(row)}
