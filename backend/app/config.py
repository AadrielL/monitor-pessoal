"""Carregamento de configurações (.env + overrides dinâmicos em SQLite)."""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR / ".env"

if ENV_FILE.exists():
    load_dotenv(dotenv_path=ENV_FILE, override=False)


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "sim", "on"}


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    raw = str(db_path) if db_path is not None else os.getenv("DATABASE_PATH", "data/monitor.db")
    p = Path(raw)
    if not p.is_absolute():
        p = BACKEND_DIR / p
    return p


@dataclass
class Settings:
    app_host: str
    app_port: int
    database_path: Path
    public_base_url: str
    app_access_pin: str
    partner_default_pin: str
    app_secret_key: str
    webhook_token: str
    ai_mode: str
    ollama_base_url: str
    ollama_model: str
    gemini_api_key: str
    gemini_model: str
    allow_gemini_fallback_for_private: bool
    imap_host: str
    imap_port: int
    imap_user: str
    imap_password: str
    imap_folder: str
    sync_interval_minutes: int
    github_repo: str = "AadrielL/monitor-pessoal"
    github_token: str = ""
    ollama_fast_model: str = "qwen2.5:1.5b"
    ollama_keep_alive: str = "20m"
    ollama_num_ctx: int = 2048
    fast_deterministic_replies: bool = True


RUNTIME_OVERRIDE_KEYS = (
    "ai_mode",
    "ollama_model",
    "gemini_model",
    "allow_gemini_fallback_for_private",
    "public_base_url",
)


def _load_db_overrides(db_path: Path) -> dict[str, str]:
    if not db_path.exists():
        return {}
    try:
        conn = sqlite3.connect(str(db_path), timeout=2.0)
        try:
            rows = conn.execute(
                "SELECT key, value FROM settings WHERE key IN (?, ?, ?, ?, ?)",
                RUNTIME_OVERRIDE_KEYS,
            ).fetchall()
            return {str(k): str(v) for k, v in rows if v is not None}
        finally:
            conn.close()
    except sqlite3.Error:
        return {}


def get_settings(db_path: str | Path | None = None) -> Settings:
    resolved_db = resolve_db_path(db_path)
    overrides = _load_db_overrides(resolved_db)

    ai_mode = overrides.get("ai_mode") or os.getenv("AI_MODE", "hybrid")
    if ai_mode not in {"hybrid", "ollama_only", "gemini_only"}:
        ai_mode = "hybrid"

    return Settings(
        app_host=os.getenv("APP_HOST", "0.0.0.0"),
        app_port=int(os.getenv("APP_PORT", "8765")),
        database_path=resolved_db,
        public_base_url=(
            overrides.get("public_base_url")
            if "public_base_url" in overrides
            else os.getenv("PUBLIC_BASE_URL", "")
        ).strip(),
        app_access_pin=os.getenv("APP_ACCESS_PIN", "1234"),
        partner_default_pin=os.getenv("PARTNER_DEFAULT_PIN", "1234"),
        app_secret_key=os.getenv("APP_SECRET_KEY", "monitor-pessoal-dev-secret-key"),
        webhook_token=os.getenv("WEBHOOK_TOKEN", ""),
        ai_mode=ai_mode,
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/"),
        ollama_model=overrides.get("ollama_model") or os.getenv("OLLAMA_MODEL", "qwen2.5:3b"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=overrides.get("gemini_model") or os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
        allow_gemini_fallback_for_private=_as_bool(
            overrides.get("allow_gemini_fallback_for_private")
            if "allow_gemini_fallback_for_private" in overrides
            else os.getenv("ALLOW_GEMINI_FALLBACK_FOR_PRIVATE"),
            default=False,
        ),
        imap_host=os.getenv("IMAP_HOST", "imap.gmail.com").strip(),
        imap_port=int(os.getenv("IMAP_PORT", "993")),
        imap_user=os.getenv("IMAP_USER", "").strip(),
        imap_password=os.getenv("IMAP_PASSWORD", "").strip(),
        imap_folder=os.getenv("IMAP_FOLDER", "INBOX").strip() or "INBOX",
        sync_interval_minutes=max(0, int(os.getenv("SYNC_INTERVAL_MINUTES", "15"))),
        github_repo=os.getenv("GITHUB_REPO", "AadrielL/monitor-pessoal").strip() or "AadrielL/monitor-pessoal",
        github_token=os.getenv("GITHUB_TOKEN", "").strip(),
        ollama_fast_model=os.getenv("OLLAMA_FAST_MODEL", "qwen2.5:1.5b").strip(),
        ollama_keep_alive=os.getenv("OLLAMA_KEEP_ALIVE", "20m").strip() or "20m",
        ollama_num_ctx=min(8192, max(512, int(os.getenv("OLLAMA_NUM_CTX", "2048")))),
        fast_deterministic_replies=_as_bool(os.getenv("FAST_DETERMINISTIC_REPLIES"), default=True),
    )
