"""Auditoria de Segurança, Detecção de Sondas/Invasões e Logs Persistentes em SQLite + Arquivo Rotativo."""

from __future__ import annotations

import datetime as dt
import json
import logging
import sqlite3
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any
from urllib.parse import unquote_plus

from fastapi import Request

from .config import get_settings
from .db import get_db, init_db, utc_now_iso

_LOGGERS: dict[str, logging.Logger] = {}

SCANNER_PATH_MARKERS = (
    "/.env",
    "/.git",
    "/wp-admin",
    "/wp-login",
    "/xmlrpc.php",
    "/phpinfo",
    "/phpmyadmin",
    "/pma",
    "/actuator",
    "/cgi-bin",
    "/.aws",
    "/.ssh",
    "/etc/passwd",
)

INJECTION_PATTERNS = (
    "union select",
    "union all select",
    "' or 1=1",
    '" or 1=1',
    "'; drop ",
    "<script",
    "javascript:",
    "../",
    "..\\",
)

SCANNER_USER_AGENTS = (
    "sqlmap",
    "nikto",
    "nmap",
    "masscan",
    "zgrab",
    "gobuster",
    "dirbuster",
    "nuclei",
)


def _get_file_logger(log_dir: Path) -> logging.Logger:
    key = str(log_dir.resolve())
    existing = _LOGGERS.get(key)
    if existing is not None:
        return existing
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "security.log"
    logger = logging.getLogger(f"monitor.security.{abs(hash(key))}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        handler = RotatingFileHandler(
            str(log_file),
            maxBytes=2 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    _LOGGERS[key] = logger
    return logger


def extract_client_ip(request: Request) -> tuple[str, str]:
    xff = (request.headers.get("X-Forwarded-For") or "").strip()
    x_real = (request.headers.get("X-Real-IP") or "").strip()
    direct = request.client.host if request.client else "unknown"
    if xff:
        first_ip = xff.split(",")[0].strip()
        return first_ip or direct, xff[:200]
    if x_real:
        return x_real[:80], xff[:200]
    return direct[:80], ""


def detect_suspicious_request(path: str, query: str = "", user_agent: str = "") -> str | None:
    raw_path = unquote_plus(path or "").lower()
    raw_query = unquote_plus(query or "").lower()
    combined = f"{raw_path}?{raw_query}"
    ua = (user_agent or "").lower()

    for marker in SCANNER_PATH_MARKERS:
        if marker in raw_path:
            return f"scanner_path:{marker}"
    for pattern in INJECTION_PATTERNS:
        if pattern in combined:
            return f"injection_pattern:{pattern.strip()}"
    for tool in SCANNER_USER_AGENTS:
        if tool in ua:
            return f"scanner_user_agent:{tool}"
    return None


def record_security_event(
    *,
    event_type: str,
    severity: str,
    client_ip: str,
    forwarded_for: str,
    user_agent: str,
    method: str,
    path: str,
    status_code: int,
    user_slug: str = "",
    details: dict[str, Any] | None = None,
    latency_ms: int = 0,
    db_path: str | Path | None = None,
) -> None:
    try:
        settings = get_settings(db_path)
        if not settings.database_path.exists():
            init_db(settings.database_path)
        now = utc_now_iso()
        sev = severity if severity in {"info", "warning", "critical"} else "info"
        details_str = json.dumps(details or {}, ensure_ascii=False)[:1000]

        with get_db(settings.database_path) as conn:
            conn.execute(
                """
                INSERT INTO security_audit_logs
                    (event_type, severity, client_ip, forwarded_for, user_agent, method, path,
                     status_code, user_slug, details_json, latency_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_type[:60],
                    sev,
                    client_ip[:80],
                    forwarded_for[:200],
                    user_agent[:200],
                    method[:16],
                    path[:240],
                    int(status_code),
                    user_slug[:60],
                    details_str,
                    max(0, int(latency_ms)),
                    now,
                ),
            )

        logger = _get_file_logger(settings.database_path.parent)
        logger.info(
            json.dumps(
                {
                    "ts": now,
                    "event": event_type,
                    "severity": sev,
                    "ip": client_ip,
                    "method": method,
                    "path": path,
                    "status": status_code,
                    "user": user_slug,
                    "latency_ms": latency_ms,
                    "details": details or {},
                },
                ensure_ascii=False,
            )
        )
    except Exception:
        # Auditoria nunca deve interromper requisições do aplicativo
        pass


def get_security_overview(conn: sqlite3.Connection, hours: int = 24) -> dict[str, Any]:
    window = max(1, min(168, int(hours)))
    since_iso = (
        dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=window)
    ).isoformat(timespec="seconds")

    rows = conn.execute(
        """
        SELECT event_type, severity, client_ip, method, path, status_code, user_slug, details_json, latency_ms, created_at
        FROM security_audit_logs
        WHERE created_at >= ?
        ORDER BY id DESC
        """,
        (since_iso,),
    ).fetchall()

    counts_by_type: dict[str, int] = {}
    ips_seen: set[str] = set()
    ip_alerts: dict[str, dict[str, Any]] = {}
    recent_critical: list[dict[str, Any]] = []

    for r in rows:
        et = str(r["event_type"])
        sev = str(r["severity"])
        ip = str(r["client_ip"] or "unknown")
        counts_by_type[et] = counts_by_type.get(et, 0) + 1
        if ip and ip != "unknown":
            ips_seen.add(ip)

        if sev in {"warning", "critical"}:
            if len(recent_critical) < 12:
                d = dict(r)
                try:
                    d["details"] = json.loads(d.get("details_json") or "{}")
                except json.JSONDecodeError:
                    d["details"] = {}
                recent_critical.append(d)

            entry = ip_alerts.setdefault(ip, {"ip": ip, "hits": 0, "last_seen": r["created_at"]})
            entry["hits"] += 1

    failed_logins = counts_by_type.get("auth_login_failed", 0)
    rate_limited = counts_by_type.get("auth_rate_limited", 0)
    invalid_webhooks = counts_by_type.get("invalid_webhook_token", 0)
    suspicious_probes = counts_by_type.get("suspicious_probe", 0)
    unauthorized = counts_by_type.get("unauthorized_access", 0)
    server_errors = counts_by_type.get("server_error", 0)

    if suspicious_probes > 0 or rate_limited > 0 or invalid_webhooks >= 3:
        threat_level = "alerta"
    elif failed_logins >= 3 or invalid_webhooks > 0 or unauthorized >= 5:
        threat_level = "elevado"
    else:
        threat_level = "normal"

    suspicious_ips = sorted(ip_alerts.values(), key=lambda x: -x["hits"])[:10]

    return {
        "window_hours": window,
        "threat_level": threat_level,
        "failed_logins_24h": failed_logins,
        "rate_limited_24h": rate_limited,
        "invalid_webhooks_24h": invalid_webhooks,
        "suspicious_probes_24h": suspicious_probes,
        "unauthorized_24h": unauthorized,
        "server_errors_24h": server_errors,
        "total_events_24h": len(rows),
        "distinct_ips_24h": len(ips_seen),
        "suspicious_ips": suspicious_ips,
        "recent_critical": recent_critical,
    }
