"""Autenticação dupla (Bearer Token + Cookie assinado), PIN PBKDF2 e Webhook Token."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import Depends, HTTPException, Request, status

from .config import get_settings
from .db import get_db, utc_now_iso

SESSION_COOKIE_NAME = "mp_session"
SESSION_TTL_SECONDS = 30 * 24 * 60 * 60


class LoginRateLimiter:
    """Rate limit simples em memória para proteger tentativas de PIN."""

    def __init__(self, max_attempts: int = 10, window_seconds: int = 300) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        bucket = self._attempts[key]
        while bucket and now - bucket[0] > self.window_seconds:
            bucket.popleft()
        if len(bucket) >= self.max_attempts:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Muitas tentativas de PIN. Aguarde alguns minutos.",
            )

    def record_failure(self, key: str) -> None:
        self._attempts[key].append(time.monotonic())

    def reset(self, key: str) -> None:
        self._attempts.pop(key, None)


login_rate_limiter = LoginRateLimiter()


def hash_pin(pin: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), bytes.fromhex(salt), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_pin_hash(pin: str, stored_hash: str) -> bool:
    try:
        alg, salt, expected_hex = stored_hash.split("$", 2)
        if alg != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), bytes.fromhex(salt), 120_000)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except (ValueError, TypeError):
        return False


def verify_user_pin(pin: str, db_path: str | Path | None = None) -> bool:
    pin = (pin or "").strip()
    if not pin:
        return False
    settings = get_settings(db_path)
    with get_db(settings.database_path) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = 'pin_hash'").fetchone()
    if row and row["value"]:
        return verify_pin_hash(pin, str(row["value"]))
    return hmac.compare_digest(pin, settings.app_access_pin)


def set_custom_pin(new_pin: str, db_path: str | Path | None = None) -> None:
    cleaned = new_pin.strip()
    if len(cleaned) < 4:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="O PIN deve ter pelo menos 4 caracteres.",
        )
    hashed = hash_pin(cleaned)
    now = utc_now_iso()
    with get_db(db_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO settings (key, value, updated_at)
            VALUES ('pin_hash', ?, ?)
            """,
            (hashed, now),
        )


def is_using_default_pin(db_path: str | Path | None = None) -> bool:
    settings = get_settings(db_path)
    if settings.database_path.exists():
        with get_db(settings.database_path) as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = 'pin_hash'").fetchone()
            if row and row["value"]:
                return False
    return settings.app_access_pin == "1234"


def _sign_payload(payload_b64: str, secret: str) -> str:
    sig = hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")


def create_session_token(secret: str, ttl_seconds: int = SESSION_TTL_SECONDS) -> str:
    now = int(time.time())
    payload = {"sub": "owner", "iat": now, "exp": now + ttl_seconds}
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = _sign_payload(payload_b64, secret)
    return f"{payload_b64}.{sig}"


def verify_session_token(token: str | None, secret: str) -> bool:
    if not token or "." not in token:
        return False
    try:
        payload_b64, sig = token.split(".", 1)
        expected = _sign_payload(payload_b64, secret)
        if not hmac.compare_digest(sig, expected):
            return False
        padding = "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64 + padding).decode("utf-8"))
        return int(payload.get("exp", 0)) > int(time.time())
    except Exception:
        return False


def extract_session_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


def verify_session(request: Request) -> str:
    settings = get_settings()
    token = extract_session_token(request)
    if not verify_session_token(token, settings.app_secret_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessão inválida ou expirada. Faça login com seu PIN.",
        )
    return "owner"


def verify_webhook_token(request: Request) -> str:
    settings = get_settings()
    expected = settings.webhook_token.strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="WEBHOOK_TOKEN não configurado no servidor.",
        )

    candidates = []
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        candidates.append(auth_header[7:].strip())
    header_token = request.headers.get("X-Webhook-Token", "")
    if header_token:
        candidates.append(header_token.strip())
    query_token = request.query_params.get("token", "")
    if query_token:
        candidates.append(query_token.strip())

    for candidate in candidates:
        if candidate and hmac.compare_digest(candidate, expected):
            return candidate

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token de webhook inválido.",
    )
