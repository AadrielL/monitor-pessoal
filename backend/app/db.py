"""Banco SQLite com modo WAL, migração v0.2 multi-usuário/casal/bancos/sonhos e seeds."""

from __future__ import annotations

import datetime as dt
import hashlib
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import get_settings, resolve_db_path

_DB_STATE_LOCK = threading.Lock()
_WAL_INITIALIZED: set[str] = set()
_DB_WRITE_EPOCH: dict[str, int] = {}


def get_db_write_epoch(db_path: str | Path | None = None) -> int:
    """Retorna o contador monotônico de escritas para invalidar caches em memória."""
    key = str(resolve_db_path(db_path))
    with _DB_STATE_LOCK:
        return _DB_WRITE_EPOCH.get(key, 0)


def bump_db_write_epoch(db_path: str | Path | None = None) -> int:
    key = str(resolve_db_path(db_path))
    with _DB_STATE_LOCK:
        nxt = _DB_WRITE_EPOCH.get(key, 0) + 1
        _DB_WRITE_EPOCH[key] = nxt
        return nxt

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    nickname TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'partner' CHECK(role IN ('admin', 'partner', 'member')),
    pin_hash TEXT NOT NULL,
    is_default_pin INTEGER NOT NULL DEFAULT 1,
    occupation TEXT NOT NULL DEFAULT '',
    work_schedule TEXT NOT NULL DEFAULT '',
    monthly_income_est REAL NOT NULL DEFAULT 0,
    is_student INTEGER NOT NULL DEFAULT 0,
    study_course TEXT NOT NULL DEFAULT '',
    study_schedule TEXT NOT NULL DEFAULT '',
    daily_routine TEXT NOT NULL DEFAULT '',
    fixed_expenses_summary TEXT NOT NULL DEFAULT '',
    interests_topics TEXT NOT NULL DEFAULT '',
    default_scope TEXT NOT NULL DEFAULT 'personal' CHECK(default_scope IN ('personal', 'couple')),
    share_finance_with_partner INTEGER NOT NULL DEFAULT 1,
    onboarding_completed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 1,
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
    user_id INTEGER NOT NULL DEFAULT 1,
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

CREATE TABLE IF NOT EXISTS bank_notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 1,
    scope TEXT NOT NULL DEFAULT 'personal',
    package_name TEXT NOT NULL DEFAULT '',
    bank_name TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL,
    parsed_type TEXT NOT NULL DEFAULT '',
    parsed_amount REAL,
    merchant TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ignored',
    reason TEXT NOT NULL DEFAULT '',
    transaction_id INTEGER,
    fingerprint TEXT NOT NULL,
    received_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bank_notifications_fp ON bank_notifications(fingerprint, created_at);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 1,
    scope TEXT NOT NULL DEFAULT 'personal' CHECK(scope IN ('personal', 'couple')),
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
    is_estimated INTEGER NOT NULL DEFAULT 0,
    estimated_min REAL,
    estimated_max REAL,
    needs_update_reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_transactions_external_id
    ON transactions(external_id) WHERE external_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(date);
CREATE INDEX IF NOT EXISTS idx_transactions_status_due ON transactions(status, due_date);

CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 1,
    scope TEXT NOT NULL DEFAULT 'personal' CHECK(scope IN ('personal', 'couple')),
    category TEXT NOT NULL,
    monthly_limit REAL NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(category, user_id, scope)
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 1,
    scope TEXT NOT NULL DEFAULT 'personal' CHECK(scope IN ('personal', 'couple')),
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
    user_id INTEGER NOT NULL DEFAULT 1,
    scope TEXT NOT NULL DEFAULT 'personal' CHECK(scope IN ('personal', 'couple')),
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    event_date TEXT NOT NULL,
    event_time TEXT,
    category TEXT NOT NULL DEFAULT 'pessoal',
    remind_days_before INTEGER NOT NULL DEFAULT 1,
    is_recurring_yearly INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 1,
    scope TEXT NOT NULL DEFAULT 'personal' CHECK(scope IN ('personal', 'couple')),
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'sonho',
    target_amount REAL NOT NULL DEFAULT 0,
    current_amount REAL NOT NULL DEFAULT 0,
    target_date TEXT,
    priority TEXT NOT NULL DEFAULT 'media',
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'completed', 'paused')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS goal_contributions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id INTEGER NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL DEFAULT 1,
    amount REAL NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    date TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_checkins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 1,
    date TEXT NOT NULL,
    mood TEXT NOT NULL DEFAULT 'bem',
    energy INTEGER NOT NULL DEFAULT 3,
    highlights TEXT NOT NULL DEFAULT '',
    essential_notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(user_id, date)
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
    user_id INTEGER NOT NULL DEFAULT 1,
    scope TEXT NOT NULL DEFAULT 'personal',
    briefing_date TEXT NOT NULL,
    period TEXT NOT NULL DEFAULT 'daily',
    content_md TEXT NOT NULL,
    ai_provider TEXT NOT NULL DEFAULT 'local-rules',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 1,
    scope TEXT NOT NULL DEFAULT 'personal',
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    ai_provider TEXT NOT NULL DEFAULT 'local-rules',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    intent TEXT NOT NULL DEFAULT '',
    privacy_route TEXT NOT NULL DEFAULT 'private',
    latency_ms INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_persona_traits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 1,
    trait_key TEXT NOT NULL,
    trait_value TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 0.7,
    evidence_count INTEGER NOT NULL DEFAULT 1,
    source TEXT NOT NULL DEFAULT 'conversation',
    updated_at TEXT NOT NULL,
    UNIQUE(user_id, trait_key)
);

CREATE TABLE IF NOT EXISTS conversation_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 1,
    scope TEXT NOT NULL DEFAULT 'personal',
    period_label TEXT NOT NULL DEFAULT '',
    summary_text TEXT NOT NULL,
    topics_json TEXT NOT NULL DEFAULT '[]',
    message_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS security_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'info' CHECK(severity IN ('info', 'warning', 'critical')),
    client_ip TEXT NOT NULL DEFAULT '',
    forwarded_for TEXT NOT NULL DEFAULT '',
    user_agent TEXT NOT NULL DEFAULT '',
    method TEXT NOT NULL DEFAULT '',
    path TEXT NOT NULL DEFAULT '',
    status_code INTEGER NOT NULL DEFAULT 200,
    user_slug TEXT NOT NULL DEFAULT '',
    details_json TEXT NOT NULL DEFAULT '{}',
    latency_ms INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_security_severity_time ON security_audit_logs(severity, created_at);
CREATE INDEX IF NOT EXISTS idx_security_ip_time ON security_audit_logs(client_ip, created_at);

CREATE TABLE IF NOT EXISTS assistant_proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 1,
    scope TEXT NOT NULL DEFAULT 'personal' CHECK(scope IN ('personal', 'couple')),
    action_type TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'approved', 'rejected')),
    result_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    resolved_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_proposals_user_status ON assistant_proposals(user_id, status, id);

CREATE TABLE IF NOT EXISTS assistant_memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 1,
    scope TEXT NOT NULL DEFAULT 'personal' CHECK(scope IN ('personal', 'couple')),
    topic TEXT NOT NULL DEFAULT 'financas',
    content TEXT NOT NULL,
    importance TEXT NOT NULL DEFAULT 'media' CHECK(importance IN ('alta', 'media', 'baixa')),
    related_tx_id INTEGER,
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'resolved')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memories_user_status ON assistant_memories(user_id, status);
"""

INITIAL_BUDGETS = [
    ("Alimentação", 800.0),
    ("Moradia", 1200.0),
    ("Transporte", 400.0),
    ("Lazer", 300.0),
    ("Assinaturas", 150.0),
    ("Saúde", 250.0),
]

INITIAL_COUPLE_BUDGETS = [
    ("Alimentação", 1200.0),
    ("Passeios & Lazer", 500.0),
    ("Casa & Contas", 1500.0),
    ("Viagens & Sonhos", 600.0),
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


def hash_pin_pbkdf2(pin: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), bytes.fromhex(salt), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def local_now() -> dt.datetime:
    return dt.datetime.now()


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {str(r["name"]) for r in rows}


def _ensure_column(conn: sqlite3.Connection, table: str, column_name: str, column_sql: str) -> None:
    if column_name not in _table_columns(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column_name} {column_sql}")


def _migrate_v02(conn: sqlite3.Connection) -> None:
    """Migra bancos v0.1.0 existentes para o schema v0.2.0 sem perder dados."""
    _ensure_column(conn, "emails", "user_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "whatsapp_notifications", "user_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "transactions", "user_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "transactions", "scope", "TEXT NOT NULL DEFAULT 'personal'")
    _ensure_column(conn, "tasks", "user_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "tasks", "scope", "TEXT NOT NULL DEFAULT 'personal'")
    _ensure_column(conn, "events", "user_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "events", "scope", "TEXT NOT NULL DEFAULT 'personal'")
    _ensure_column(conn, "briefings", "user_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "briefings", "scope", "TEXT NOT NULL DEFAULT 'personal'")
    _ensure_column(conn, "chat_messages", "user_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "chat_messages", "scope", "TEXT NOT NULL DEFAULT 'personal'")

    # Migra budgets caso tenha vindo da v0.1.0 (sem user_id/scope)
    budget_cols = _table_columns(conn, "budgets")
    if "user_id" not in budget_cols or "scope" not in budget_cols:
        conn.execute("ALTER TABLE budgets RENAME TO budgets_old_v01")
        conn.execute(
            """
            CREATE TABLE budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL DEFAULT 1,
                scope TEXT NOT NULL DEFAULT 'personal' CHECK(scope IN ('personal', 'couple')),
                category TEXT NOT NULL,
                monthly_limit REAL NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(category, user_id, scope)
            )
            """
        )
        conn.execute(
            """
            INSERT INTO budgets (user_id, scope, category, monthly_limit, updated_at)
            SELECT 1, 'personal', category, monthly_limit, updated_at FROM budgets_old_v01
            """
        )
        conn.execute("DROP TABLE budgets_old_v01")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_transactions_user_scope ON transactions(user_id, scope, date)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_user_scope ON tasks(user_id, scope, status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_events_user_scope ON events(user_id, scope, event_date)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_goals_user_scope ON goals(user_id, scope, status)")


def _migrate_v03(conn: sqlite3.Connection) -> None:
    """Migra bancos existentes para o schema v0.3.0 (débitos estimados, propostas e memória)."""
    _ensure_column(conn, "transactions", "is_estimated", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "transactions", "estimated_min", "REAL")
    _ensure_column(conn, "transactions", "estimated_max", "REAL")
    _ensure_column(conn, "transactions", "needs_update_reason", "TEXT NOT NULL DEFAULT ''")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_transactions_estimated ON transactions(user_id, scope, is_estimated, status)"
    )


def _migrate_v04(conn: sqlite3.Connection) -> None:
    """Migra bancos existentes para v0.4.0 (persona adaptativa, contexto FTS5 e logs de segurança)."""
    _ensure_column(conn, "chat_messages", "metadata_json", "TEXT NOT NULL DEFAULT '{}'")
    _ensure_column(conn, "chat_messages", "intent", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(conn, "chat_messages", "privacy_route", "TEXT NOT NULL DEFAULT 'private'")
    _ensure_column(conn, "chat_messages", "latency_ms", "INTEGER NOT NULL DEFAULT 0")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_chat_user_id ON chat_messages(user_id, id)")

    try:
        conn.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS chat_messages_fts USING fts5(content, user_id UNINDEXED, msg_id UNINDEXED)"
        )
        conn.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(content, user_id UNINDEXED, mem_id UNINDEXED)"
        )
    except sqlite3.OperationalError:
        pass


def _migrate_v05(conn: sqlite3.Connection) -> None:
    """Índices compostos da v0.5.0 para consultas financeiras, propostas, memórias e auditoria."""
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_tx_user_scope_status_date ON transactions(user_id, scope, status, date)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_proposals_user_status ON assistant_proposals(user_id, status, id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_memories_user_status ON assistant_memories(user_id, status, importance, id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_security_logs_created_sev ON security_audit_logs(created_at, severity)"
    )


@contextmanager
def get_db(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    path = resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    key = str(path)
    conn = sqlite3.connect(key, timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        with _DB_STATE_LOCK:
            needs_wal = key not in _WAL_INITIALIZED
            if needs_wal:
                _WAL_INITIALIZED.add(key)
        if needs_wal:
            conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA temp_store=MEMORY;")
        conn.execute("PRAGMA cache_size=-16000;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=5000;")
        changes_before = conn.total_changes
        yield conn
        had_writes = conn.total_changes > changes_before
        conn.commit()
        if had_writes:
            bump_db_write_epoch(path)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None) -> Path:
    path = resolve_db_path(db_path)
    settings = get_settings(path)
    with get_db(path) as conn:
        conn.executescript(SCHEMA_SQL)
        _migrate_v02(conn)
        _migrate_v03(conn)
        _migrate_v04(conn)
        _migrate_v05(conn)
        now = utc_now_iso()

        seeded_v1 = conn.execute(
            "SELECT value FROM settings WHERE key = 'initial_seed_v1'"
        ).fetchone()
        if not seeded_v1:
            for category, limit_val in INITIAL_BUDGETS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO budgets (user_id, scope, category, monthly_limit, updated_at)
                    VALUES (1, 'personal', ?, ?, ?)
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
                "INSERT OR REPLACE INTO settings (key, value, updated_at) VALUES ('initial_seed_v1', 'done', ?)",
                (now,),
            )

        seeded_v2 = conn.execute(
            "SELECT value FROM settings WHERE key = 'initial_users_v2'"
        ).fetchone()
        if not seeded_v2:
            adriel_pin = settings.app_access_pin or "1234"
            lud_pin = settings.partner_default_pin or "1234"

            # Preserva pin_hash antigo caso exista na tabela settings
            legacy_pin_row = conn.execute(
                "SELECT value FROM settings WHERE key = 'pin_hash'"
            ).fetchone()
            adriel_hash = (
                str(legacy_pin_row["value"])
                if legacy_pin_row and legacy_pin_row["value"]
                else hash_pin_pbkdf2(adriel_pin)
            )
            adriel_default = 0 if legacy_pin_row else (1 if adriel_pin == "1234" else 0)

            conn.execute(
                """
                INSERT OR IGNORE INTO users
                    (slug, full_name, nickname, role, pin_hash, is_default_pin,
                     default_scope, share_finance_with_partner, onboarding_completed, created_at, updated_at)
                VALUES ('adriel', 'Adriel Morais', 'Adriel', 'admin', ?, ?, 'personal', 1, 0, ?, ?)
                """,
                (adriel_hash, adriel_default, now, now),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO users
                    (slug, full_name, nickname, role, pin_hash, is_default_pin,
                     default_scope, share_finance_with_partner, onboarding_completed, created_at, updated_at)
                VALUES ('ludmylla', 'Ludmylla Teixeira', 'Ludmylla', 'partner', ?, ?, 'couple', 1, 0, ?, ?)
                """,
                (hash_pin_pbkdf2(lud_pin), 1 if lud_pin == "1234" else 0, now, now),
            )
            for category, limit_val in INITIAL_COUPLE_BUDGETS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO budgets (user_id, scope, category, monthly_limit, updated_at)
                    VALUES (1, 'couple', ?, ?, ?)
                    """,
                    (category, limit_val, now),
                )
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value, updated_at) VALUES ('initial_users_v2', 'done', ?)",
                (now,),
            )
    return path
