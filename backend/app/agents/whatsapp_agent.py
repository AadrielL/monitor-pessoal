"""Agente de WhatsApp: triagem e deduplicação de notificações recebidas do celular."""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from pathlib import Path
from typing import Any

from ..ai.router import HybridAIRouter
from ..db import get_db
from ..security import resolve_user_row
from .base import BaseAgent

NOISE_PATTERNS = (
    re.compile(r"^\d+\s+novas?\s+mensagens?", re.IGNORECASE),
    re.compile(r"^verificando\s+novas\s+mensagens", re.IGNORECASE),
    re.compile(r"^whatsapp\s+web\s+est[aá]\s+ativo", re.IGNORECASE),
    re.compile(r"^toque\s+para\s+mais\s+detalhes", re.IGNORECASE),
    re.compile(r"^backup\s+em\s+andamento", re.IGNORECASE),
)

HIGH_URGENCY_WORDS = (
    "urgente",
    "emergencia",
    "emergência",
    "agora",
    "rapido",
    "rápido",
    "pix",
    "boleto",
    "vence hoje",
    "atrasado",
    "reuniao",
    "reunião",
    "hospital",
    "socorro",
    "importante",
    "me liga",
    "cade voce",
    "cadê você",
)

MEDIUM_WORDS = (
    "amanha",
    "amanhã",
    "hoje",
    "horario",
    "horário",
    "combinado",
    "confirmar",
    "consegue",
    "pode",
    "favor",
    "trabalho",
    "prova",
    "entrega",
)


def classify_whatsapp_message(sender: str, message: str) -> tuple[str, int]:
    low = f"{sender} {message}".lower()
    if any(w in low for w in HIGH_URGENCY_WORDS):
        return "alta", 1
    if "?" in message or any(w in low for w in MEDIUM_WORDS):
        return "media", 1
    return "baixa", 0


def ingest_whatsapp_notification(
    db_path: str | Path | None,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Valida, filtra ruído, deduplica e grava notificação vinda do Flutter/MacroDroid."""
    app_name = str(payload.get("app") or payload.get("app_name") or "WhatsApp").strip()[:60]
    title = str(payload.get("title") or "").strip()
    sender = str(payload.get("sender") or payload.get("contact") or title or "Contato").strip()[:140]
    group_name = str(payload.get("group") or payload.get("group_name") or "").strip()[:140]
    message = str(payload.get("message") or payload.get("text") or payload.get("body") or "").strip()

    # Formato comum do WhatsApp em grupos: title="Nome do Grupo" e message="João: texto" ou title="Grupo (3 msgs): João"
    if not group_name and ":" in title and len(title.split(":", 1)[0]) <= 50:
        maybe_group, maybe_sender = title.split(":", 1)
        if maybe_sender.strip():
            group_name = maybe_group.strip()[:140]
            sender = maybe_sender.strip()[:140]

    if not message:
        return {"stored": False, "reason": "empty"}

    if any(pat.search(message) for pat in NOISE_PATTERNS):
        return {"stored": False, "reason": "noise_filtered"}

    fp_raw = f"{sender.lower()}|{group_name.lower()}|{message.lower()}"
    fingerprint = hashlib.sha256(fp_raw.encode("utf-8")).hexdigest()[:24]

    now_dt = dt.datetime.now(dt.timezone.utc)
    cutoff_iso = (now_dt - dt.timedelta(minutes=5)).isoformat(timespec="seconds")
    now_iso = now_dt.isoformat(timespec="seconds")
    received_at = str(payload.get("received_at") or now_iso)

    urgency, needs_reply = classify_whatsapp_message(sender, message)
    user_slug = str(payload.get("user_slug") or "").strip() or None
    raw_uid = payload.get("user_id")
    uid_arg = int(raw_uid) if raw_uid is not None else None

    with get_db(db_path) as conn:
        u_row = resolve_user_row(conn, user_id=uid_arg, user_slug=user_slug)
        uid = int(u_row["id"]) if u_row else 1

        dup = conn.execute(
            """
            SELECT id FROM whatsapp_notifications
            WHERE user_id = ? AND fingerprint = ? AND created_at >= ?
            LIMIT 1
            """,
            (uid, fingerprint, cutoff_iso),
        ).fetchone()
        if dup:
            return {"stored": False, "reason": "duplicate", "existing_id": dup["id"]}

        cur = conn.execute(
            """
            INSERT INTO whatsapp_notifications
                (user_id, app_name, sender, group_name, title, message, received_at,
                 fingerprint, urgency, needs_reply, is_resolved, ai_note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '', ?)
            """,
            (
                uid,
                app_name,
                sender,
                group_name,
                title[:180],
                message[:2000],
                received_at,
                fingerprint,
                urgency,
                needs_reply,
                now_iso,
            ),
        )
        row = conn.execute(
            "SELECT * FROM whatsapp_notifications WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()

    return {"stored": True, "item": dict(row)}


class WhatsAppAgent(BaseAgent):
    name = "whatsapp"
    display_name = "Agente de WhatsApp"
    description = "Organiza notificações recebidas do celular por urgência e pendência de resposta."
    privacy = "private"

    async def run(
        self,
        db_path: str | Path | None,
        ai_router: HybridAIRouter,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ctx = context or {}
        with get_db(db_path) as conn:
            pending_rows = conn.execute(
                """
                SELECT id, sender, group_name, message, urgency, needs_reply, received_at
                FROM whatsapp_notifications
                WHERE is_resolved = 0
                ORDER BY
                    CASE urgency WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END,
                    id DESC
                LIMIT 20
                """
            ).fetchall()

        if not pending_rows:
            return {
                "status": "ok",
                "ai_provider": "local-rules",
                "items_processed": 0,
                "summary": "Nenhuma notificação pendente do WhatsApp no momento.",
                "details": {"pending": 0, "high": 0, "needs_reply": 0},
            }

        high_count = sum(1 for r in pending_rows if r["urgency"] == "alta")
        reply_count = sum(1 for r in pending_rows if r["needs_reply"] == 1)

        ai_provider = "local-rules"
        ai_summary = ""
        if not ctx.get("skip_ai"):
            lines = "\n".join(
                f"- [{r['urgency']}] {r['sender']}"
                + (f" ({r['group_name']})" if r["group_name"] else "")
                + f": {r['message'][:120]}"
                for r in pending_rows[:8]
            )
            ai_res = await ai_router.generate(
                prompt=(
                    "Organize em até 3 linhas as notificações pendentes do WhatsApp abaixo, "
                    "indicando o que exige resposta primeiro:\n\n" + lines
                ),
                system_prompt="Você é um assistente pessoal conciso em PT-BR.",
                privacy="private",
                max_tokens=220,
            )
            ai_provider = ai_res["provider"]
            if ai_res["text"]:
                ai_summary = ai_res["text"]

        summary = (
            f"{len(pending_rows)} notificação(ões) pendente(s) "
            f"({high_count} alta urgência, {reply_count} aguardando resposta)."
        )
        if ai_summary:
            summary = f"{summary}\n{ai_summary}"

        return {
            "status": "ok",
            "ai_provider": ai_provider,
            "items_processed": len(pending_rows),
            "summary": summary,
            "details": {
                "pending": len(pending_rows),
                "high": high_count,
                "needs_reply": reply_count,
            },
        }
