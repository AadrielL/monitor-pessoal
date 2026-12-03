"""Rotas de Perfil Vivo e Onboarding guiado (trabalho, estudos, rotina, modo casal)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ..db import get_db, utc_now_iso
from ..security import get_current_user, public_user_dict

router = APIRouter(prefix="/api/users", tags=["users"])


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    nickname: str | None = Field(default=None, min_length=1, max_length=60)
    occupation: str | None = Field(default=None, max_length=120)
    work_schedule: str | None = Field(default=None, max_length=120)
    monthly_income_est: float | None = Field(default=None, ge=0)
    is_student: int | None = Field(default=None, ge=0, le=1)
    study_course: str | None = Field(default=None, max_length=120)
    study_schedule: str | None = Field(default=None, max_length=120)
    daily_routine: str | None = Field(default=None, max_length=1000)
    fixed_expenses_summary: str | None = Field(default=None, max_length=1000)
    interests_topics: str | None = Field(default=None, max_length=400)
    default_scope: str | None = Field(default=None, pattern="^(personal|couple)$")
    share_finance_with_partner: int | None = Field(default=None, ge=0, le=1)


class OnboardingRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    nickname: str | None = Field(default=None, min_length=1, max_length=60)
    occupation: str = ""
    work_schedule: str = ""
    monthly_income_est: float = Field(default=0.0, ge=0)
    is_student: int = Field(default=0, ge=0, le=1)
    study_course: str = ""
    study_schedule: str = ""
    daily_routine: str = ""
    fixed_expenses_summary: str = ""
    interests_topics: str = ""
    default_scope: str = Field(default="couple", pattern="^(personal|couple)$")
    share_finance_with_partner: int = Field(default=1, ge=0, le=1)
    first_goal_title: str | None = None
    first_goal_amount: float | None = Field(default=None, gt=0)
    first_goal_scope: str = Field(default="couple", pattern="^(personal|couple)$")
    first_goal_date: str | None = None


@router.get("/profile")
def get_profile(current_user: dict = Depends(get_current_user)) -> dict:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (current_user["id"],)).fetchone()
        partner = conn.execute(
            """
            SELECT id, slug, full_name, nickname, role, occupation, default_scope
            FROM users
            WHERE id != ?
            ORDER BY id ASC
            LIMIT 1
            """,
            (current_user["id"],),
        ).fetchone()
    return {
        "user": public_user_dict(row),
        "partner": dict(partner) if partner else None,
    }


@router.patch("/profile")
def update_profile(
    body: ProfileUpdateRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    fields: list[str] = []
    params: list[Any] = []
    for col in (
        "full_name",
        "nickname",
        "occupation",
        "work_schedule",
        "monthly_income_est",
        "is_student",
        "study_course",
        "study_schedule",
        "daily_routine",
        "fixed_expenses_summary",
        "interests_topics",
        "default_scope",
        "share_finance_with_partner",
    ):
        val = getattr(body, col)
        if val is not None:
            fields.append(f"{col} = ?")
            params.append(val.strip() if isinstance(val, str) else val)

    if not fields:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nenhum campo enviado para atualizar.",
        )

    now = utc_now_iso()
    fields.append("updated_at = ?")
    params.append(now)
    params.append(current_user["id"])

    with get_db() as conn:
        conn.execute(f"UPDATE users SET {', '.join(fields)} WHERE id = ?", params)
        row = conn.execute("SELECT * FROM users WHERE id = ?", (current_user["id"],)).fetchone()
    return {"ok": True, "user": public_user_dict(row)}


@router.post("/onboarding")
def complete_onboarding(
    body: OnboardingRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    now = utc_now_iso()
    uid = int(current_user["id"])
    full_name = (body.full_name or current_user["full_name"]).strip()
    nickname = (body.nickname or current_user["nickname"]).strip()

    created_goal: dict[str, Any] | None = None
    with get_db() as conn:
        conn.execute(
            """
            UPDATE users
            SET full_name = ?,
                nickname = ?,
                occupation = ?,
                work_schedule = ?,
                monthly_income_est = ?,
                is_student = ?,
                study_course = ?,
                study_schedule = ?,
                daily_routine = ?,
                fixed_expenses_summary = ?,
                interests_topics = ?,
                default_scope = ?,
                share_finance_with_partner = ?,
                onboarding_completed = 1,
                updated_at = ?
            WHERE id = ?
            """,
            (
                full_name,
                nickname,
                body.occupation.strip(),
                body.work_schedule.strip(),
                round(body.monthly_income_est, 2),
                body.is_student,
                body.study_course.strip(),
                body.study_schedule.strip(),
                body.daily_routine.strip(),
                body.fixed_expenses_summary.strip(),
                body.interests_topics.strip(),
                body.default_scope,
                body.share_finance_with_partner,
                now,
                uid,
            ),
        )

        if body.first_goal_title and body.first_goal_title.strip():
            cur = conn.execute(
                """
                INSERT INTO goals
                    (user_id, scope, title, description, category, target_amount, current_amount,
                     target_date, priority, status, created_at, updated_at)
                VALUES (?, ?, ?, 'Objetivo inicial do onboarding', 'sonho', ?, 0, ?, 'alta', 'active', ?, ?)
                """,
                (
                    uid,
                    body.first_goal_scope,
                    body.first_goal_title.strip()[:160],
                    round(float(body.first_goal_amount or 1000.0), 2),
                    body.first_goal_date[:10] if body.first_goal_date else None,
                    now,
                    now,
                ),
            )
            g_row = conn.execute("SELECT * FROM goals WHERE id = ?", (cur.lastrowid,)).fetchone()
            created_goal = dict(g_row) if g_row else None

        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()

    return {
        "ok": True,
        "user": public_user_dict(user_row),
        "created_goal": created_goal,
    }
