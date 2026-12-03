"""Aplicação FastAPI principal do servidor Monitor Pessoal Multi-Agente."""

from __future__ import annotations

import asyncio
import contextlib
import os
import socket
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from .agents.orchestrator import OrchestratorAgent
from .ai.router import close_shared_http_client, warmup_ollama
from .config import get_settings
from .db import init_db
from .routers import agenda, agents, assistant, auth, dashboard, finance, goals, inbox, interests, security, users, voice
from .security import decode_session_token, extract_session_token
from .security_audit import detect_suspicious_request, extract_client_ip, record_security_event
from .version import APP_VERSION


def _detect_local_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        sock.close()


async def _scheduler_loop(interval_minutes: int) -> None:
    orchestrator = OrchestratorAgent()
    await asyncio.sleep(20)
    while True:
        try:
            await orchestrator.run_all(include_network_sync=True)
        except Exception:
            pass
        await asyncio.sleep(max(60, interval_minutes * 60))


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    settings = get_settings()
    task: asyncio.Task[None] | None = None
    warmup_task: asyncio.Task[None] | None = None
    disable_sched = os.getenv("DISABLE_SCHEDULER", "0").strip() == "1"
    if not disable_sched:
        warmup_task = asyncio.create_task(warmup_ollama(settings))
        if settings.sync_interval_minutes > 0:
            task = asyncio.create_task(_scheduler_loop(settings.sync_interval_minutes))
    try:
        yield
    finally:
        for bg_task in (task, warmup_task):
            if bg_task is not None:
                bg_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await bg_task
        await close_shared_http_client()


app = FastAPI(
    title="Monitor Pessoal Multi-Agente API",
    version=APP_VERSION,
    description="Servidor pessoal para E-mail, WhatsApp, Finanças, Agenda, Programações e IA Híbrida.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(dashboard.router)
app.include_router(inbox.router)
app.include_router(finance.router)
app.include_router(goals.router)
app.include_router(agenda.router)
app.include_router(interests.router)
app.include_router(agents.router)
app.include_router(assistant.router)
app.include_router(security.router)
app.include_router(voice.router)


@app.middleware("http")
async def security_audit_middleware(request: Request, call_next):
    t0 = time.perf_counter()
    client_ip, forwarded_for = extract_client_ip(request)
    ua = request.headers.get("user-agent", "")[:200]
    path = request.url.path
    query = request.url.query
    suspect_reason = detect_suspicious_request(path, query, ua)

    user_slug = ""
    try:
        settings = get_settings()
        tok = extract_session_token(request)
        payload = decode_session_token(tok, settings.app_secret_key)
        if payload and payload.get("sub"):
            user_slug = str(payload["sub"])
    except Exception:
        pass

    try:
        response = await call_next(request)
    except Exception as exc:
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        record_security_event(
            event_type="suspicious_probe" if suspect_reason else "server_error",
            severity="critical" if suspect_reason else "warning",
            client_ip=client_ip,
            forwarded_for=forwarded_for,
            user_agent=ua,
            method=request.method,
            path=path,
            status_code=500,
            user_slug=user_slug,
            details={"reason": suspect_reason or str(exc)[:180]},
            latency_ms=latency_ms,
        )
        raise

    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")

    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    status_code = response.status_code

    event_type: str | None = None
    severity = "info"
    details: dict = {}

    if suspect_reason:
        event_type = "suspicious_probe"
        severity = "critical"
        details = {"reason": suspect_reason, "query": query[:120]}
    elif status_code == 429:
        event_type = "auth_rate_limited"
        severity = "critical"
    elif status_code in (401, 403):
        if "/api/webhooks/" in path:
            event_type = "invalid_webhook_token"
            severity = "critical"
        elif path == "/api/auth/login":
            event_type = "auth_login_failed"
            severity = "warning"
        else:
            event_type = "unauthorized_access"
            severity = "warning"
    elif status_code >= 500:
        event_type = "server_error"
        severity = "warning"
    elif path == "/api/auth/login" and request.method == "POST" and status_code == 200:
        event_type = "auth_login_success"
        severity = "info"
    elif request.method in {"POST", "PUT", "PATCH", "DELETE"} and not path.startswith("/api/webhooks/"):
        event_type = "api_mutation"
        severity = "info"

    if event_type is not None:
        record_security_event(
            event_type=event_type,
            severity=severity,
            client_ip=client_ip,
            forwarded_for=forwarded_for,
            user_agent=ua,
            method=request.method,
            path=path,
            status_code=status_code,
            user_slug=user_slug,
            details=details,
            latency_ms=latency_ms,
        )

    return response


@app.get("/health")
def health() -> dict:
    return {"ok": True, "version": APP_VERSION}


@app.get("/", response_class=HTMLResponse)
def server_home() -> str:
    settings = get_settings()
    local_ip = _detect_local_ip()
    local_url = f"http://{local_ip}:{settings.app_port}"
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Monitor Pessoal — Servidor Ativo</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 24px; }}
    .card {{ max-width: 680px; margin: 24px auto; background: #1e293b; border: 1px solid #334155; border-radius: 16px; padding: 24px; }}
    .badge {{ display: inline-block; background: #064e3b; color: #6ee7b7; padding: 4px 12px; border-radius: 999px; font-size: 13px; font-weight: 600; }}
    code {{ background: #0f172a; padding: 3px 8px; border-radius: 6px; color: #38bdf8; }}
    a {{ color: #34d399; }}
    li {{ margin: 8px 0; line-height: 1.5; }}
  </style>
</head>
<body>
  <div class="card">
    <span class="badge">Online · v{APP_VERSION}</span>
    <h1>Monitor Pessoal Multi-Agente</h1>
    <p>O servidor do seu PC está rodando normalmente e pronto para receber conexões do aplicativo Flutter (Redmi / Moto E7).</p>
    <ul>
      <li><strong>Endereço na rede Wi-Fi de casa:</strong> <code>{local_url}</code></li>
      <li><strong>Modo de IA configurado:</strong> <code>{settings.ai_mode}</code> (Ollama: <code>{settings.ollama_model}</code>)</li>
      <li><strong>Documentação interativa da API:</strong> <a href="/docs">/docs</a> · <a href="/health">/health</a></li>
    </ul>
    <p>No aplicativo Flutter, informe a URL acima (ou sua URL HTTPS da VPS Hostinger quando estiver fora de casa) e entre com seu PIN.</p>
  </div>
</body>
</html>"""
