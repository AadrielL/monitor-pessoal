"""Parser e ingestão automática de notificações bancárias (Nubank e bancos brasileiros)."""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from pathlib import Path
from typing import Any

from ..db import get_db
from ..security import resolve_user_row
from .importers import infer_category, parse_br_amount

BANK_PACKAGE_MAP: dict[str, str] = {
    "com.nu.production": "Nubank",
    "br.com.intermedium": "Inter",
    "com.mercadopago.wallet": "Mercado Pago",
    "com.picpay": "PicPay",
    "com.itau": "Itaú",
    "com.itau.pers": "Itaú",
    "com.bradesco": "Bradesco",
    "com.bradesco.next": "Next",
    "com.santander.app": "Santander",
    "br.com.bb.android": "Banco do Brasil",
    "br.com.gabba.Caixa": "Caixa",
    "br.gov.caixa.tem": "Caixa Tem",
    "com.c6bank.app": "C6 Bank",
    "br.com.uol.ps.myaccount": "PagBank",
}

IGNORE_BANK_KEYWORDS = (
    "recusada",
    "recusado",
    "negada",
    "negado",
    "cancelada",
    "cancelado",
    "saldo insuficiente",
    "sem limite",
    "fatura fechou",
    "fatura está fechada",
    "fatura esta fechada",
    "fatura disponível",
    "fatura disponivel",
    "fatura vence",
    "emprestimo",
    "empréstimo",
    "pré-aprovado",
    "pre-aprovado",
    "oferta especial",
    "indique amigos",
    "cashback disponível",
    "código de verificação",
    "codigo de verificacao",
    "token de segurança",
    "chave pix cadastrada",
    "nova chave pix",
    "aumente seu limite",
)

INCOME_BANK_HINTS = (
    "você recebeu",
    "voce recebeu",
    "transferência recebida",
    "transferencia recebida",
    "pix recebido",
    "pagamento recebido",
    "depósito recebido",
    "deposito recebido",
    "estorno",
    "devolução",
    "devolucao",
    "reembolso",
    "rendimento",
    "salário",
    "salario",
    "creditado",
)

EXPENSE_BANK_HINTS = (
    "compra",
    "gastou",
    "aprovada",
    "aprovado",
    "débito",
    "debito",
    "crédito",
    "credito",
    "pix enviado",
    "transferência enviada",
    "transferencia enviada",
    "você enviou",
    "voce enviou",
    "você transferiu",
    "voce transferiu",
    "pagamento realizado",
    "pagamento efetuado",
    "boleto pago",
    "saque",
    "debitado",
)

BRL_AMOUNT_RE = re.compile(r"R\$\s*([\d\.]+,\d{2})", re.IGNORECASE)
MERCHANT_PATTERNS = (
    re.compile(r"\bem\s+([A-Za-z0-9À-ÿ][A-Za-z0-9À-ÿ\s\.\-\*/&_]{1,50}?)(?:\s+no\s+valor|\s+de\s+R\$|\.|,|!|$)", re.IGNORECASE),
    re.compile(r"\bpara\s+([A-Za-z0-9À-ÿ][A-Za-z0-9À-ÿ\s\.\-&]{1,50}?)(?:\s+no\s+valor|\s+de\s+R\$|\.|,|!|$)", re.IGNORECASE),
    re.compile(r"\bde\s+([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ\s\.\-&]{2,50}?)(?:\s+via|\.|,|!|$)", re.IGNORECASE),
)


def detect_bank_name(package_name: str, app_name: str = "") -> str:
    pkg = (package_name or "").strip()
    if pkg in BANK_PACKAGE_MAP:
        return BANK_PACKAGE_MAP[pkg]
    if app_name.strip():
        return app_name.strip()[:60]
    if "nu" in pkg.lower():
        return "Nubank"
    return "Banco"


def _extract_merchant(text: str, bank_name: str, tx_type: str) -> str:
    for pat in MERCHANT_PATTERNS:
        m = pat.search(text)
        if m:
            candidate = re.sub(r"\s+", " ", m.group(1)).strip(" .,-")
            if candidate and not candidate.lower().startswith("r$") and len(candidate) >= 2:
                return candidate[:80]
    return f"Recebido ({bank_name})" if tx_type == "income" else f"Compra ({bank_name})"


def parse_bank_notification(
    bank_name: str,
    title: str,
    message: str,
    received_at: str = "",
) -> dict[str, Any]:
    """Interpreta notificação bancária e retorna ação ('record' | 'ignore') e campos extraídos."""
    combined = f"{title} {message}".strip()
    low = combined.lower()

    if not combined:
        return {"action": "ignore", "reason": "empty"}

    for kw in IGNORE_BANK_KEYWORDS:
        if kw in low:
            return {"action": "ignore", "reason": f"filtered:{kw}"}

    amt_match = BRL_AMOUNT_RE.search(combined)
    if not amt_match:
        return {"action": "ignore", "reason": "no_amount"}

    amount = parse_br_amount(amt_match.group(1))
    if amount is None or amount <= 0:
        return {"action": "ignore", "reason": "invalid_amount"}

    has_income = any(h in low for h in INCOME_BANK_HINTS)
    has_expense = any(h in low for h in EXPENSE_BANK_HINTS)

    if has_income:
        tx_type = "income"
    elif has_expense:
        tx_type = "expense"
    else:
        return {"action": "ignore", "reason": "non_transactional"}

    merchant = _extract_merchant(combined, bank_name, tx_type)
    description = f"{bank_name}: {merchant}"[:150]
    category = infer_category(f"{merchant} {combined}", tx_type)

    tx_date = (received_at or "")[:10]
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", tx_date):
        tx_date = dt.date.today().isoformat()

    return {
        "action": "record",
        "type": tx_type,
        "amount": round(float(amount), 2),
        "merchant": merchant,
        "description": description,
        "category": category,
        "date": tx_date,
    }


def ingest_bank_notification(
    db_path: str | Path | None,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Valida, deduplica e contabiliza automaticamente notificações do Nubank/bancos."""
    pkg = str(payload.get("package") or payload.get("package_name") or "").strip()
    app_name = str(payload.get("bank") or payload.get("app") or payload.get("app_name") or "").strip()
    bank_name = detect_bank_name(pkg, app_name)
    title = str(payload.get("title") or "").strip()
    message = str(payload.get("message") or payload.get("text") or payload.get("body") or "").strip()
    user_slug = str(payload.get("user_slug") or "").strip() or None
    raw_user_id = payload.get("user_id")
    user_id_arg = int(raw_user_id) if raw_user_id is not None else None
    scope = str(payload.get("scope") or "personal").strip().lower()
    if scope not in {"personal", "couple"}:
        scope = "personal"

    now_dt = dt.datetime.now(dt.timezone.utc)
    now_iso = now_dt.isoformat(timespec="seconds")
    received_at = str(payload.get("received_at") or now_iso)
    cutoff_iso = (now_dt - dt.timedelta(minutes=2)).isoformat(timespec="seconds")

    parsed = parse_bank_notification(bank_name, title, message, received_at)

    with get_db(db_path) as conn:
        user_row = resolve_user_row(conn, user_id=user_id_arg, user_slug=user_slug)
        uid = int(user_row["id"]) if user_row else 1

        fp_raw = f"{uid}|{bank_name.lower()}|{title.lower()}|{message.lower()}"
        fingerprint = hashlib.sha256(fp_raw.encode("utf-8")).hexdigest()[:24]

        if parsed["action"] == "ignore":
            cur_log = conn.execute(
                """
                INSERT INTO bank_notifications
                    (user_id, scope, package_name, bank_name, title, message, parsed_type,
                     parsed_amount, merchant, status, reason, transaction_id, fingerprint, received_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, '', NULL, '', 'ignored', ?, NULL, ?, ?, ?)
                """,
                (uid, scope, pkg[:100], bank_name, title[:180], message[:1000], parsed["reason"], fingerprint, received_at, now_iso),
            )
            log_row = conn.execute("SELECT * FROM bank_notifications WHERE id = ?", (cur_log.lastrowid,)).fetchone()
            return {
                "stored": False,
                "status": "ignored",
                "reason": parsed["reason"],
                "notification": dict(log_row),
                "transaction": None,
            }

        dup = conn.execute(
            """
            SELECT id, transaction_id FROM bank_notifications
            WHERE fingerprint = ? AND status = 'recorded' AND created_at >= ?
            LIMIT 1
            """,
            (fingerprint, cutoff_iso),
        ).fetchone()

        if dup:
            cur_log = conn.execute(
                """
                INSERT INTO bank_notifications
                    (user_id, scope, package_name, bank_name, title, message, parsed_type,
                     parsed_amount, merchant, status, reason, transaction_id, fingerprint, received_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'duplicate', 'recent_duplicate', ?, ?, ?, ?)
                """,
                (
                    uid,
                    scope,
                    pkg[:100],
                    bank_name,
                    title[:180],
                    message[:1000],
                    parsed["type"],
                    parsed["amount"],
                    parsed["merchant"],
                    dup["transaction_id"],
                    fingerprint,
                    received_at,
                    now_iso,
                ),
            )
            log_row = conn.execute("SELECT * FROM bank_notifications WHERE id = ?", (cur_log.lastrowid,)).fetchone()
            return {
                "stored": False,
                "status": "duplicate",
                "reason": "recent_duplicate",
                "notification": dict(log_row),
                "transaction": None,
            }

        ext_id = f"bank:{uid}:{fingerprint}:{now_iso[:16]}"
        cur_tx = conn.execute(
            """
            INSERT INTO transactions
                (user_id, scope, type, amount, description, category, date, due_date,
                 status, source, external_id, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 'paid', 'bank_notification', ?, ?, ?)
            """,
            (
                uid,
                scope,
                parsed["type"],
                parsed["amount"],
                parsed["description"],
                parsed["category"],
                parsed["date"],
                ext_id,
                f"{bank_name} automático",
                now_iso,
            ),
        )
        tx_id = cur_tx.lastrowid
        tx_row = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()

        cur_log = conn.execute(
            """
            INSERT INTO bank_notifications
                (user_id, scope, package_name, bank_name, title, message, parsed_type,
                 parsed_amount, merchant, status, reason, transaction_id, fingerprint, received_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'recorded', 'ok', ?, ?, ?, ?)
            """,
            (
                uid,
                scope,
                pkg[:100],
                bank_name,
                title[:180],
                message[:1000],
                parsed["type"],
                parsed["amount"],
                parsed["merchant"],
                tx_id,
                fingerprint,
                received_at,
                now_iso,
            ),
        )
        log_row = conn.execute("SELECT * FROM bank_notifications WHERE id = ?", (cur_log.lastrowid,)).fetchone()

    return {
        "stored": True,
        "status": "recorded",
        "reason": "ok",
        "notification": dict(log_row),
        "transaction": dict(tx_row),
    }
