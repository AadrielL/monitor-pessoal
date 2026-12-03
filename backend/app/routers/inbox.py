"""Rotas de Inbox: Webhook WhatsApp (por usuário) e E-mails IMAP."""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from ..agents.email_agent import EmailAgent
from ..agents.whatsapp_agent import ingest_whatsapp_notification
from ..db import get_db
from ..security import get_current_user, verify_session, verify_webhook_token

router = APIRouter(prefix="/api", tags=["inbox"])


class WhatsAppPatchRequest(BaseModel):
    is_resolved: int | None = None
    urgency: str | None = None
    needs_reply: int | None = None
    ai_note: str | None = None


class WhatsAppTestRequest(BaseModel):
    sender: str = "Maria (Teste)"
    group: str = ""
    message: str = "Oi! Consegue me enviar o Pix hoje até 18h?"


class EmailPatchRequest(BaseModel):
    is_read: int | None = None


def parse_tolerant_payload(raw_bytes: bytes, content_type: str, query_params: dict[str, str]) -> dict[str, Any]:
    """Aceita JSON normal, JSON com quebras de linha cruas do MacroDroid, form-urlencoded ou query params."""
    text = raw_bytes.decode("utf-8", errors="replace").strip() if raw_bytes else ""
    payload: dict[str, Any] = {}

    if text:
        if "application/x-www-form-urlencoded" in content_type.lower():
            parsed_qs = parse_qs(text, keep_blank_values=True)
            payload = {k: v[0] if v else "" for k, v in parsed_qs.items()}
        else:
            try:
                loaded = json.loads(text)
                if isinstance(loaded, dict):
                    payload = loaded
            except json.JSONDecodeError:
                sanitized = text.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")
                sanitized = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", sanitized)
                try:
                    loaded = json.loads(sanitized)
                    if isinstance(loaded, dict):
                        payload = loaded
                except json.JSONDecodeError:
                    if "=" in text and not text.lstrip().startswith("{"):
                        parsed_qs = parse_qs(text, keep_blank_values=True)
                        payload = {k: v[0] if v else "" for k, v in parsed_qs.items()}
                    else:
                        payload = {"message": text, "sender": "WhatsApp"}

    for key in (
        "app",
        "app_name",
        "package",
        "package_name",
        "bank",
        "sender",
        "contact",
        "title",
        "group",
        "group_name",
        "message",
        "text",
        "body",
        "received_at",
        "user_slug",
        "user_id",
        "scope",
    ):
        if key not in payload and key in query_params and query_params[key]:
            payload[key] = query_params[key]

    return payload


@router.post("/webhooks/whatsapp")
async def receive_whatsapp_webhook(
    request: Request,
    _: str = Depends(verify_webhook_token),
) -> dict:
    raw_bytes = await request.body()
    content_type = request.headers.get("content-type", "")
    query_dict = {k: v for k, v in request.query_params.items()}
    payload = parse_tolerant_payload(raw_bytes, content_type, query_dict)
    result = ingest_whatsapp_notification(None, payload)
    return {"ok": True, **result}


@router.get("/whatsapp")
def list_whatsapp(
    resolved: str = "0",
    urgency: str | None = None,
    q: str | None = None,
    limit: int = 50,
    current_user: dict = Depends(get_current_user),
) -> dict:
    clauses: list[str] = ["user_id = ?"]
    params: list[Any] = [int(current_user["id"])]

    if resolved in {"0", "1"}:
        clauses.append("is_resolved = ?")
        params.append(int(resolved))
    if urgency in {"alta", "media", "baixa"}:
        clauses.append("urgency = ?")
        params.append(urgency)
    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(sender LIKE ? OR group_name LIKE ? OR message LIKE ?)")
        params.extend([like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}"
    params.append(min(200, max(1, limit)))

    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM whatsapp_notifications
            {where_sql}
            ORDER BY is_resolved ASC,
                CASE urgency WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END,
                id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()

    return {"items": [dict(r) for r in rows]}


@router.patch("/whatsapp/{item_id}")
def update_whatsapp(
    item_id: int,
    body: WhatsAppPatchRequest,
    _: str = Depends(verify_session),
) -> dict:
    updates: list[str] = []
    params: list[Any] = []
    if body.is_resolved is not None:
        updates.append("is_resolved = ?")
        params.append(1 if body.is_resolved else 0)
    if body.urgency in {"alta", "media", "baixa"}:
        updates.append("urgency = ?")
        params.append(body.urgency)
    if body.needs_reply is not None:
        updates.append("needs_reply = ?")
        params.append(1 if body.needs_reply else 0)
    if body.ai_note is not None:
        updates.append("ai_note = ?")
        params.append(body.ai_note[:500])

    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nada para atualizar.")

    params.append(item_id)
    with get_db() as conn:
        cur = conn.execute(
            f"UPDATE whatsapp_notifications SET {', '.join(updates)} WHERE id = ?",
            params,
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notificação não encontrada.")
        row = conn.execute("SELECT * FROM whatsapp_notifications WHERE id = ?", (item_id,)).fetchone()
    return {"item": dict(row)}


@router.post("/whatsapp/test")
def test_whatsapp_notification(
    body: WhatsAppTestRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    res = ingest_whatsapp_notification(
        None,
        {
            "app": "WhatsApp (Simulado)",
            "user_id": current_user["id"],
            "user_slug": current_user["slug"],
            "sender": body.sender,
            "group": body.group,
            "message": body.message,
        },
    )
    return {"ok": True, **res}


@router.get("/emails")
def list_emails(
    category: str | None = None,
    unread: str | None = None,
    financial: str | None = None,
    q: str | None = None,
    limit: int = 50,
    _: str = Depends(verify_session),
) -> dict:
    clauses: list[str] = []
    params: list[Any] = []

    if category and category != "all":
        clauses.append("category = ?")
        params.append(category)
    if unread in {"0", "1"}:
        clauses.append("is_read = ?")
        params.append(0 if unread == "1" else 1)
    if financial in {"0", "1"}:
        clauses.append("has_financial_data = ?")
        params.append(int(financial))
    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(sender LIKE ? OR subject LIKE ? OR snippet LIKE ?)")
        params.extend([like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(min(200, max(1, limit)))

    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM emails
            {where_sql}
            ORDER BY received_at DESC, id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()

    return {"items": [dict(r) for r in rows]}


@router.patch("/emails/{item_id}")
def update_email(
    item_id: int,
    body: EmailPatchRequest,
    _: str = Depends(verify_session),
) -> dict:
    if body.is_read is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Informe is_read.")
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE emails SET is_read = ? WHERE id = ?",
            (1 if body.is_read else 0, item_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="E-mail não encontrado.")
        row = conn.execute("SELECT * FROM emails WHERE id = ?", (item_id,)).fetchone()
    return {"item": dict(row)}


@router.post("/emails/sync")
async def sync_emails(_: str = Depends(verify_session)) -> dict:
    report = await EmailAgent().execute()
    return {"ok": report["status"] != "error", "report": report}
