"""Rotas de autenticação por PIN com Bearer Token e Cookie assinado."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel

from ..config import get_settings
from ..security import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    create_session_token,
    extract_session_token,
    is_using_default_pin,
    login_rate_limiter,
    set_custom_pin,
    verify_session,
    verify_session_token,
    verify_user_pin,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    pin: str


class ChangePinRequest(BaseModel):
    current_pin: str
    new_pin: str


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response) -> dict:
    client_ip = request.client.host if request.client else "unknown"
    login_rate_limiter.check(client_ip)

    if not verify_user_pin(body.pin):
        login_rate_limiter.record_failure(client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="PIN incorreto.",
        )

    login_rate_limiter.reset(client_ip)
    settings = get_settings()
    token = create_session_token(settings.app_secret_key)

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
        "using_default_pin": is_using_default_pin(),
    }


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(SESSION_COOKIE_NAME)
    return {"ok": True}


@router.get("/me")
def me(request: Request) -> dict:
    settings = get_settings()
    token = extract_session_token(request)
    authenticated = verify_session_token(token, settings.app_secret_key)
    return {
        "authenticated": authenticated,
        "using_default_pin": is_using_default_pin(),
    }


@router.post("/change-pin")
def change_pin(body: ChangePinRequest, _: str = Depends(verify_session)) -> dict:
    if not verify_user_pin(body.current_pin):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="PIN atual incorreto.",
        )
    set_custom_pin(body.new_pin)
    return {"ok": True, "using_default_pin": False}
