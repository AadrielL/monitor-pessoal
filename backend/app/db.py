"""Banco SQLite com modo WAL, schema completo e seed inicial idempotente."""

from __future__ import annotations

import datetime as dt
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import resolve_db_path

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL,
    folder TEXT NOT NULL DEFAULT 'INBOX',
    sender TEXT NOT NULL,
    subject TEXT NOT NULL,
    snippet TEXT NOT NULL DEFAULT '',
    body_preview TEXT NOT NULL DEFAULT '',
    received_at TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'geral',
    priority TEXT NOT NULL DEFAULT 'media',
    is_read INTEGER NOT NULL DEFAULT 0,
    has_financial_data INTEGER NOT NULL DEFAULT 0,
    ai_summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(uid, folder)
);

CREATE TABLE IF NOT EXISTS whatsapp_notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    app_name TEXT NOT NULL DEFAULT 'WhatsApp',
    sender TEXT NOT NULL,
    group_name TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL,
    received_at TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    urgency TEXT NOT NULL DEFAULT 'media',
    needs_reply INTEGER NOT NULL DEFAULT 0,
    is_resolved INTEGER NOT NULL DEFAULT 0,
    ai_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL CHECK(type IN ('income', 'expense')),
    amount REAL NOT NULL,
    description TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'Outros',
    date TEXT NOT NULL,
    due_date TEXT,
    status TEXT NOT NULL DEFAULT 'paid' CHECK(status IN ('paid', 'pending')),
    source TEXT NOT NULL DEFAULT 'manual',
    external_id TEXT,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_transactions_external_id
    ON transactions(external_id) WHERE external_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(date);
CREATE INDEX IF NOT EXISTS idx_transactions_status_due ON transactions(status, due_date);

CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL UNIQUE,
    monthly_limit REAL NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    due_date TEXT,
    due_time TEXT,
    priority TEXT NOT NULL DEFAULT 'media',
    category TEXT NOT NULL DEFAULT 'pessoal',
    status TEXT NOT NULL DEFAULT 'todo',
    source TEXT NOT NULL DEFAULT 'manual',
    external_id TEXT,
    created_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_tasks_external_id
    ON tasks(external_id) WHERE external_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    event_date TEXT NOT NULL,
    event_time TEXT,
    category TEXT NOT NULL DEFAULT 'pessoal',
    remind_days_before INTEGER NOT NULL DEFAULT 1,
    is_recurring_yearly INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS interest_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    source_type TEXT NOT NULL CHECK(source_type IN ('rss', 'web_watch')),
    topic TEXT NOT NULL DEFAULT 'programacao',
    keywords TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    last_hash TEXT,
    last_checked_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS interest_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER NOT NULL REFERENCES interest_sources(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    topic TEXT NOT NULL DEFAULT 'programacao',
    published_at TEXT NOT NULL,
    matched_keywords TEXT NOT NULL DEFAULT '',
    is_saved INTEGER NOT NULL DEFAULT 0,
    is_read INTEGER NOT NULL DEFAULT 0,
    fingerprint TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_name TEXT NOT NULL,
    status TEXT NOT NULL,
    ai_provider TEXT NOT NULL DEFAULT 'local-rules',
    items_processed INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL DEFAULT '',
    details_json TEXT NOT NULL DEFAULT '{}',
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS briefings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    briefing_date TEXT NOT NULL,
    period TEXT NOT NULL DEFAULT 'daily',
    content_md TEXT NOT NULL,
    ai_provider TEXT NOT NULL DEFAULT 'local-rules',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    ai_provider TEXT NOT NULL DEFAULT 'local-rules',
    created_at TEXT NOT NULL
);
"""

INITIAL_BUDGETS = [
    ("Alimentação", 800.0),
    ("Moradia", 1200.0),
    ("Transporte", 400.0),
    ("Lazer", 300.0),
    ("Assinaturas", 150.0),
    ("Saúde", 250.0),
]

INITIAL_INTEREST_SOURCES = [
    (
        "TabNews",
        "https://www.tabnews.com.br/recentes/rss",
        "rss",
        "programacao",
        "python,flutter,ia,backend,carreira,arquitetura",
    ),
    (
        "Dev.to",
        "https://dev.to/feed",
        "rss",
        "programacao",
        "python,flutter,fastapi,ai,docker,android",
    ),
    (
        "Hacker News",
        "https://hnrss.org/frontpage",
        "rss",
        "tecnologia",
        "python,ai,llm,local,open source,flutter",
    ),
    (
        "G1 Tecnologia",
        "https://g1.globo.com/rss/g1/tecnologia/",
        "rss",
        "tecnologia",
        "ia,celular,android,seguranca,aplicativo",
    ),
    (
        "Jovem Nerd",
        "https://jovemnerd.com.br/feed/",
        "rss",
        "eventos",
        "evento,serie,filme,jogo,lancamento,festival",
    ),
]


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def local_now() -> dt.datetime:
    return dt.datetime.now()


@contextmanager
def get_db(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    path = resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=5000;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None) -> Path:
    path = resolve_db_path(db_path)
    with get_db(path) as conn:
        conn.executescript(SCHEMA_SQL)
        now = utc_now_iso()
        seeded = conn.execute(
            "SELECT value FROM settings WHERE key = 'initial_seed_v1'"
        ).fetchone()
        if not seeded:
            for category, limit_val in INITIAL_BUDGETS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO budgets (category, monthly_limit, updated_at)
                    VALUES (?, ?, ?)
                    """,
                    (category, limit_val, now),
                )
            for name, url, src_type, topic, keywords in INITIAL_INTEREST_SOURCES:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO interest_sources
                        (name, url, source_type, topic, keywords, enabled, created_at)
                    VALUES (?, ?, ?, ?, ?, 1, ?)
                    """,
                    (name, url, src_type, topic, keywords, now),
                )
            conn.execute(
                """
                INSERT OR REPLACE INTO settings (key, value, updated_at)
                VALUES ('initial_seed_v1', 'done', ?)
                """,
                (now,),
            )
    return path
