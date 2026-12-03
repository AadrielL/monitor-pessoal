"""Agente de E-mail: sincroniza IMAP, classifica e cria boletos/tarefas automáticas."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..ai.router import HybridAIRouter
from ..config import get_settings
from ..db import get_db, utc_now_iso
from ..services.email_imap import extract_financial_info, fetch_recent_emails_async
from .base import BaseAgent


def classify_email(subject: str, body: str, has_financial: bool) -> tuple[str, str]:
    text = f"{subject} {body}".lower()
    if has_financial:
        prio = "alta" if any(k in text for k in ("vencimento", "vence", "boleto", "fatura", "atraso")) else "media"
        return "financeiro", prio
    if any(k in text for k in ("urgente", "prazo", "entrevista", "reuniao", "reunião", "contrato", "importante")):
        return "trabalho", "alta"
    if any(k in text for k in ("github", "python", "flutter", "newsletter", "dev", "release", "tech")):
        return "programacao", "baixa"
    if any(k in text for k in ("evento", "ingresso", "show", "voo", "reserva", "confirmacao", "confirmação")):
        return "eventos", "media"
    return "geral", "baixa"


class EmailAgent(BaseAgent):
    name = "email"
    display_name = "Agente de E-mail"
    description = "Sincroniza caixa IMAP, resume mensagens importantes e extrai boletos/Pix."
    privacy = "private"

    async def run(
        self,
        db_path: str | Path | None,
        ai_router: HybridAIRouter,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        settings = get_settings(db_path)
        ctx = context or {}
        fetched: list[dict[str, Any]] | None = ctx.get("fetched_emails")

        if fetched is None:
            if not settings.imap_user or not settings.imap_password:
                with get_db(db_path) as conn:
                    unread_count = conn.execute(
                        "SELECT COUNT(*) FROM emails WHERE is_read = 0"
                    ).fetchone()[0]
                return {
                    "status": "warning",
                    "ai_provider": "local-rules",
                    "items_processed": 0,
                    "summary": (
                        f"IMAP não configurado no .env (e-mails armazenados não lidos: {unread_count}). "
                        "Configure IMAP_USER e IMAP_PASSWORD (Senha de App) para sincronizar."
                    ),
                    "details": {"configured": False, "unread_count": unread_count},
                }
            fetched = await fetch_recent_emails_async(
                host=settings.imap_host,
                port=settings.imap_port,
                user=settings.imap_user,
                password=settings.imap_password,
                folder=settings.imap_folder,
                limit=int(ctx.get("limit", 25)),
            )

        now = utc_now_iso()
        new_emails = 0
        financial_created = 0
        tasks_created = 0
        high_priority_subjects: list[str] = []

        with get_db(db_path) as conn:
            for item in fetched:
                uid = str(item.get("uid", ""))
                folder = str(item.get("folder", settings.imap_folder))
                sender = str(item.get("sender", ""))
                subject = str(item.get("subject", "(Sem assunto)"))
                snippet = str(item.get("snippet", ""))
                body_preview = str(item.get("body_preview", snippet))
                received_at = str(item.get("received_at", now))

                fin = extract_financial_info(subject, body_preview, sender, received_at)
                has_fin = bool(fin.get("is_financial"))
                category, priority = classify_email(subject, body_preview, has_fin)

                if priority == "alta":
                    high_priority_subjects.append(subject)

                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO emails
                        (uid, folder, sender, subject, snippet, body_preview, received_at,
                         category, priority, is_read, has_financial_data, ai_summary, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, '', ?)
                    """,
                    (
                        uid,
                        folder,
                        sender,
                        subject,
                        snippet,
                        body_preview,
                        received_at,
                        category,
                        priority,
                        1 if has_fin else 0,
                        now,
                    ),
                )
                if cur.rowcount > 0:
                    new_emails += 1

                if has_fin and fin.get("amount"):
                    tx_ext_id = f"email:{folder}:{uid}"
                    tx_cur = conn.execute(
                        """
                        INSERT OR IGNORE INTO transactions
                            (type, amount, description, category, date, due_date, status, source, external_id, notes, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, 'email_auto', ?, ?, ?)
                        """,
                        (
                            fin["type"],
                            fin["amount"],
                            fin["description"],
                            fin["category"],
                            fin["date"],
                            fin.get("due_date"),
                            fin["status"],
                            tx_ext_id,
                            f"Extraído de e-mail ({sender[:60]})",
                            now,
                        ),
                    )
                    if tx_cur.rowcount > 0:
                        financial_created += 1

                    if fin["status"] == "pending" and fin.get("due_date"):
                        task_ext_id = f"email_task:{folder}:{uid}"
                        t_cur = conn.execute(
                            """
                            INSERT OR IGNORE INTO tasks
                                (title, description, due_date, priority, category, status, source, external_id, created_at)
                            VALUES (?, ?, ?, 'alta', 'financas', 'todo', 'email_auto', ?, ?)
                            """,
                            (
                                f"Pagar: {subject[:80]} (R$ {fin['amount']:.2f})",
                                f"Identificado no e-mail de {sender[:80]}",
                                fin["due_date"],
                                task_ext_id,
                                now,
                            ),
                        )
                        if t_cur.rowcount > 0:
                            tasks_created += 1

            unread_rows = conn.execute(
                "SELECT id, sender, subject, snippet, priority FROM emails WHERE is_read = 0 ORDER BY received_at DESC LIMIT 6"
            ).fetchall()

        ai_provider = "local-rules"
        ai_summary = ""
        if unread_rows and not ctx.get("skip_ai"):
            bullet_list = "\n".join(
                f"- [{r['priority']}] {r['subject']} (de {r['sender'][:40]}): {r['snippet'][:110]}"
                for r in unread_rows
            )
            ai_res = await ai_router.generate(
                prompt=(
                    "Resuma em até 3 tópicos curtos os e-mails abaixo em português, destacando "
                    "urgências, boletos ou ações necessárias:\n\n" + bullet_list
                ),
                system_prompt="Você é um assistente pessoal objetivo. Responda apenas com fatos dos e-mails.",
                privacy="private",
                max_tokens=260,
            )
            ai_provider = ai_res["provider"]
            if ai_res["text"]:
                ai_summary = ai_res["text"]

        base_summary = (
            f"{len(fetched)} e-mail(s) verificado(s), {new_emails} novo(s), "
            f"{financial_created} lançamento(s) financeiro(s) e {tasks_created} lembrete(s) criado(s)."
        )
        if ai_summary:
            base_summary = f"{base_summary}\n{ai_summary}"

        return {
            "status": "ok",
            "ai_provider": ai_provider,
            "items_processed": len(fetched),
            "summary": base_summary,
            "details": {
                "checked": len(fetched),
                "new_emails": new_emails,
                "financial_created": financial_created,
                "tasks_created": tasks_created,
                "high_priority": high_priority_subjects[:5],
            },
        }
