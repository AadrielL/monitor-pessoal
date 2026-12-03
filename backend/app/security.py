"""Autenticação dupla por usuário (Bearer Token + Cookie assinado), PIN PBKDF2 e Webhook Token."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request, status

from .config import get_settings
from .db import get_db, hash_pin_pbkdf2, init_db, utc_now_iso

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
    return hash_pin_pbkdf2(pin)


def verify_pin_hash(pin: str, stored_hash: str) -> bool:
    try:
        alg, salt, expected_hex = stored_hash.split("$", 2)
        if alg != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), bytes.fromhex(salt), 120_000)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except (ValueError, TypeError):
        return False


def public_user_dict(row: Any) -> dict[str, Any]:
    d = dict(row)
    d.pop("pin_hash", None)
    return d


def resolve_user_row(
    conn: Any,
    user_id: int | None = None,
    user_slug: str | None = None,
    name: str | None = None,
) -> Any | None:
    if user_id is not None:
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user_slug and user_slug.strip():
        return conn.execute(
            "SELECT * FROM users WHERE LOWER(slug) = LOWER(?)",
            (user_slug.strip(),),
        ).fetchone()
    if name and name.strip():
        q = name.strip()
        return conn.execute(
            """
            SELECT * FROM users
            WHERE LOWER(full_name) = LOWER(?) OR LOWER(nickname) = LOWER(?)
            LIMIT 1
            """,
            (q, q),
        ).fetchone()
    return conn.execute(
        "SELECT * FROM users WHERE slug = 'adriel' OR id = 1 ORDER BY id ASC LIMIT 1"
    ).fetchone()


def verify_user_credentials(
    pin: str,
    user_id: int | None = None,
    user_slug: str | None = None,
    name: str | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    cleaned_pin = (pin or "").strip()
    if not cleaned_pin:
        return None
    settings = get_settings(db_path)
    if not settings.database_path.exists():
        init_db(settings.database_path)

    with get_db(settings.database_path) as conn:
        user_row = resolve_user_row(conn, user_id=user_id, user_slug=user_slug, name=name)
        if not user_row:
            return None

        if verify_pin_hash(cleaned_pin, str(user_row["pin_hash"])):
            return public_user_dict(user_row)

        # Fallback seguro caso APP_ACCESS_PIN / PARTNER_DEFAULT_PIN do .env tenha sido sobrescrito antes de trocar o PIN
        if int(user_row["is_default_pin"]) == 1:
            if user_row["slug"] == "adriel" and hmac.compare_digest(cleaned_pin, settings.app_access_pin):
                return public_user_dict(user_row)
            if user_row["slug"] == "ludmylla" and hmac.compare_digest(cleaned_pin, settings.partner_default_pin):
                return public_user_dict(user_row)

    return None


def verify_user_pin(pin: str, db_path: str | Path | None = None) -> bool:
    return verify_user_credentials(pin, db_path=db_path) is not None


def set_user_pin(user_id: int, new_pin: str, db_path: str | Path | None = None) -> None:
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
            "UPDATE users SET pin_hash = ?, is_default_pin = 0, updated_at = ? WHERE id = ?",
            (hashed, now, user_id),
        )
        if user_id == 1:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value, updated_at) VALUES ('pin_hash', ?, ?)",
                (hashed, now),
            )


def set_custom_pin(new_pin: str, db_path: str | Path | None = None, user_id: int = 1) -> None:
    set_user_pin(user_id, new_pin, db_path=db_path)


def is_using_default_pin(db_path: str | Path | None = None, user_id: int = 1) -> bool:
    settings = get_settings(db_path)
    if not settings.database_path.exists():
        return settings.app_access_pin == "1234"
    with get_db(settings.database_path) as conn:
        row = conn.execute("SELECT is_default_pin FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is not None:
            return int(row["is_default_pin"]) == 1
    return settings.app_access_pin == "1234"


def _sign_payload(payload_b64: str, secret: str) -> str:
    sig = hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")


def create_session_token(
    secret: str,
    user_id: int = 1,
    slug: str = "adriel",
    ttl_seconds: int = SESSION_TTL_SECONDS,
) -> str:
    now = int(time.time())
    payload = {"sub": slug, "uid": user_id, "iat": now, "exp": now + ttl_seconds}
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = _sign_payload(payload_b64, secret)
    return f"{payload_b64}.{sig}"


def decode_session_token(token: str | None, secret: str) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig = token.split(".", 1)
        expected = _sign_payload(payload_b64, secret)
        if not hmac.compare_digest(sig, expected):
            return None
        padding = "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64 + padding).decode("utf-8"))
        if int(payload.get("exp", 0)) <= int(time.time()):
            return None
        return payload
    except Exception:
        return None


def verify_session_token(token: str | None, secret: str) -> bool:
    return decode_session_token(token, secret) is not None


def extract_session_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


def get_current_user(request: Request) -> dict[str, Any]:
    settings = get_settings()
    token = extract_session_token(request)
    payload = decode_session_token(token, settings.app_secret_key)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessão inválida ou expirada. Faça login com seu PIN.",
        )

    uid = payload.get("uid")
    slug = payload.get("sub")
    if not settings.database_path.exists():
        init_db(settings.database_path)

    with get_db(settings.database_path) as conn:
        user_row = resolve_user_row(
            conn,
            user_id=int(uid) if uid is not None else None,
            user_slug=str(slug) if slug and uid is None else None,
        )
        if not user_row:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Perfil não encontrado.",
            )
        return public_user_dict(user_row)


def verify_session(request: Request) -> str:
    user = get_current_user(request)
    return str(user["slug"])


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
