"""Rotas de autenticação multi-usuário por perfil + PIN (Bearer Token e Cookie)."""

from __future__ import annotations

import re
import unicodedata

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from ..config import get_settings
from ..db import INITIAL_BUDGETS, get_db, init_db, utc_now_iso
from ..security_audit import extract_client_ip
from ..security import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    create_session_token,
    decode_session_token,
    extract_session_token,
    get_current_user,
    hash_pin,
    is_using_default_pin,
    login_rate_limiter,
    public_user_dict,
    resolve_user_row,
    set_user_pin,
    verify_user_credentials,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    pin: str
    user_id: int | None = None
    user_slug: str | None = None
    name: str | None = None


class RegisterProfileRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    nickname: str | None = Field(default=None, max_length=60)
    pin: str = Field(min_length=4, max_length=32)
    role: str = Field(default="member", pattern="^(partner|member)$")
    default_scope: str = Field(default="couple", pattern="^(personal|couple)$")


class ChangePinRequest(BaseModel):
    current_pin: str
    new_pin: str


def _slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text.strip().lower())
    ascii_txt = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "-", ascii_txt).strip("-") or "usuario"


@router.get("/profiles")
def list_profiles() -> dict:
    settings = get_settings()
    if not settings.database_path.exists():
        init_db(settings.database_path)
    with get_db(settings.database_path) as conn:
        rows = conn.execute(
            """
            SELECT id, slug, full_name, nickname, role, default_scope, onboarding_completed
            FROM users
            ORDER BY id ASC
            """
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/register-profile", status_code=status.HTTP_201_CREATED)
def register_profile(body: RegisterProfileRequest) -> dict:
    settings = get_settings()
    if not settings.database_path.exists():
        init_db(settings.database_path)

    full_name = body.full_name.strip()
    nickname = (body.nickname or full_name.split()[0]).strip()[:60]
    base_slug = _slugify(nickname or full_name)
    now = utc_now_iso()

    with get_db(settings.database_path) as conn:
        slug = base_slug
        suffix = 2
        while conn.execute("SELECT id FROM users WHERE slug = ?", (slug,)).fetchone():
            slug = f"{base_slug}-{suffix}"
            suffix += 1

        cur = conn.execute(
            """
            INSERT INTO users
                (slug, full_name, nickname, role, pin_hash, is_default_pin,
                 default_scope, share_finance_with_partner, onboarding_completed, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 0, ?, 1, 0, ?, ?)
            """,
            (
                slug,
                full_name,
                nickname,
                body.role,
                hash_pin(body.pin.strip()),
                body.default_scope,
                now,
                now,
            ),
        )
        new_uid = cur.lastrowid
        for cat, limit_val in INITIAL_BUDGETS:
            conn.execute(
                """
                INSERT OR IGNORE INTO budgets (user_id, scope, category, monthly_limit, updated_at)
                VALUES (?, 'personal', ?, ?, ?)
                """,
                (new_uid, cat, limit_val, now),
            )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (new_uid,)).fetchone()
    return {"ok": True, "user": public_user_dict(row)}


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response) -> dict:
    client_ip, _ = extract_client_ip(request)
    login_rate_limiter.check(client_ip)

    user = verify_user_credentials(
        body.pin,
        user_id=body.user_id,
        user_slug=body.user_slug,
        name=body.name,
    )
    if not user:
        login_rate_limiter.record_failure(client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="PIN ou perfil incorreto.",
        )

    login_rate_limiter.reset(client_ip)
    settings = get_settings()
    token = create_session_token(
        settings.app_secret_key,
        user_id=int(user["id"]),
        slug=str(user["slug"]),
    )

    is_https = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "").lower() == "https"
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=is_https,
    )
    return {
        "ok": True,
        "token": token,
        "user": user,
        "using_default_pin": bool(user.get("is_default_pin", 0)),
    }


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(SESSION_COOKIE_NAME)
    return {"ok": True}


@router.get("/me")
def me(request: Request) -> dict:
    settings = get_settings()
    token = extract_session_token(request)
    payload = decode_session_token(token, settings.app_secret_key)
    if not payload:
        return {
            "authenticated": False,
            "user": None,
            "using_default_pin": is_using_default_pin(),
        }

    if not settings.database_path.exists():
        init_db(settings.database_path)

    with get_db(settings.database_path) as conn:
        row = resolve_user_row(
            conn,
            user_id=int(payload["uid"]) if payload.get("uid") is not None else None,
            user_slug=str(payload.get("sub") or "") or None,
        )
    if not row:
        return {
            "authenticated": False,
            "user": None,
            "using_default_pin": is_using_default_pin(),
        }
    user = public_user_dict(row)
    return {
        "authenticated": True,
        "user": user,
        "using_default_pin": bool(user.get("is_default_pin", 0)),
    }


@router.post("/change-pin")
def change_pin(
    body: ChangePinRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    verified = verify_user_credentials(body.current_pin, user_id=uid)
    if not verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="PIN atual incorreto.",
        )
    set_user_pin(uid, body.new_pin)
    return {"ok": True, "using_default_pin": False}
