"""Cliente IMAP SSL e extrator de informações financeiras de e-mails brasileiros."""

from __future__ import annotations

import asyncio
import datetime as dt
import email
import imaplib
import re
from email.header import decode_header
from email.message import Message
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any


class _HTMLTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = False
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style", "head"}:
            self._skip = True
        elif tag.lower() in {"p", "br", "div", "li", "tr", "h1", "h2", "h3"}:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "head"}:
            self._skip = False

    def handle_data(self, data: str) -> None:
        if not self._skip and data.strip():
            self._parts.append(data.strip() + " ")

    def text(self) -> str:
        raw = "".join(self._parts)
        return re.sub(r"\n{2,}", "\n", re.sub(r"[ \t]+", " ", raw)).strip()


def strip_html(html_text: str) -> str:
    parser = _HTMLTextExtractor()
    parser.feed(html_text or "")
    parser.close()
    return parser.text()


def decode_mime_str(value: str | None) -> str:
    if not value:
        return ""
    chunks: list[str] = []
    for part, charset in decode_header(value):
        if isinstance(part, bytes):
            enc = charset or "utf-8"
            try:
                chunks.append(part.decode(enc, errors="replace"))
            except LookupError:
                chunks.append(part.decode("utf-8", errors="replace"))
        else:
            chunks.append(str(part))
    return "".join(chunks).strip()


def _decode_part_payload(part: Message) -> str:
    payload = part.get_payload(decode=True)
    if payload is None:
        raw = part.get_payload()
        return raw if isinstance(raw, str) else ""
    charset = part.get_content_charset() or "utf-8"
    for enc in (charset, "utf-8", "latin-1"):
        try:
            return payload.decode(enc, errors="replace")
        except LookupError:
            continue
    return payload.decode("utf-8", errors="replace")


def extract_email_body(msg: Message) -> str:
    plain_parts: list[str] = []
    html_parts: list[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            disp = (part.get("Content-Disposition") or "").lower()
            if "attachment" in disp:
                continue
            ctype = (part.get_content_type() or "").lower()
            if ctype == "text/plain":
                plain_parts.append(_decode_part_payload(part))
            elif ctype == "text/html":
                html_parts.append(_decode_part_payload(part))
    else:
        ctype = (msg.get_content_type() or "").lower()
        body = _decode_part_payload(msg)
        if ctype == "text/html":
            html_parts.append(body)
        else:
            plain_parts.append(body)

    if plain_parts:
        text = "\n".join(p.strip() for p in plain_parts if p.strip())
        return re.sub(r"\s+\n", "\n", text).strip()
    if html_parts:
        return strip_html("\n".join(html_parts))
    return ""


def _parse_email_date(raw_date: str | None) -> str:
    if not raw_date:
        return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    try:
        parsed = parsedate_to_datetime(raw_date)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.isoformat(timespec="seconds")
    except Exception:
        return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


FINANCIAL_KEYWORDS = (
    "boleto",
    "fatura",
    "vencimento",
    "vence em",
    "pix",
    "comprovante",
    "cobranca",
    "cobrança",
    "debito",
    "débito",
    "salario",
    "salário",
    "recebido",
    "parcela",
    "nota fiscal",
    "nubank",
    "inter",
    "itau",
    "itaú",
    "bradesco",
    "santander",
    "mercado pago",
    "picpay",
    "caixa",
    "energia",
    "agua",
    "água",
    "internet",
    "cartao",
    "cartão",
    "pagamento",
)

INCOME_HINTS = (
    "pix recebido",
    "transferencia recebida",
    "transferência recebida",
    "salario",
    "salário",
    "reembolso",
    "deposito recebido",
    "depósito recebido",
    "voce recebeu",
    "você recebeu",
    "pagamento recebido",
)

PAID_HINTS = (
    "comprovante",
    "pagamento aprovado",
    "pagamento confirmado",
    "pago com sucesso",
    "compra aprovada",
    "pix realizado",
    "pix enviado",
    "pix recebido",
    "recebido",
)

AMOUNT_RE = re.compile(r"R\$\s*([\d\.]+,\d{2})", re.IGNORECASE)
DUE_WITH_LABEL_RE = re.compile(
    r"(?:vencimento|vence(?:\s+em)?|data\s+de\s+pagamento)[^\d]{0,20}(\d{2}/\d{2}/\d{2,4})",
    re.IGNORECASE,
)
GENERIC_BR_DATE_RE = re.compile(r"\b(\d{2}/\d{2}/\d{4})\b")


def _br_date_to_iso(raw_date: str) -> str | None:
    parts = raw_date.strip().split("/")
    if len(parts) != 3:
        return None
    day, month, year = parts
    if len(year) == 2:
        year = f"20{year}"
    try:
        parsed = dt.date(int(year), int(month), int(day))
        return parsed.isoformat()
    except ValueError:
        return None


def _parse_brl_match(num_str: str) -> float | None:
    cleaned = num_str.replace(".", "").replace(",", ".").strip()
    try:
        val = float(cleaned)
        return val if val > 0 else None
    except ValueError:
        return None


def extract_financial_info(
    subject: str,
    body: str,
    sender: str = "",
    received_at: str = "",
) -> dict[str, Any]:
    """Detecta cobranças, boletos, faturas e Pix em um e-mail brasileiro."""
    combined = f"{subject}\n{body}\n{sender}".lower()
    has_keyword = any(kw in combined for kw in FINANCIAL_KEYWORDS)
    amount_matches = AMOUNT_RE.findall(f"{subject}\n{body}")
    amount = _parse_brl_match(amount_matches[0]) if amount_matches else None

    is_financial = bool(has_keyword and (amount is not None or "boleto" in combined or "fatura" in combined))
    if not is_financial:
        return {"is_financial": False}

    due_date: str | None = None
    due_match = DUE_WITH_LABEL_RE.search(f"{subject}\n{body}")
    if due_match:
        due_date = _br_date_to_iso(due_match.group(1))
    else:
        generic_match = GENERIC_BR_DATE_RE.search(f"{subject}\n{body}")
        if generic_match:
            due_date = _br_date_to_iso(generic_match.group(1))

    tx_type = "income" if any(h in combined for h in INCOME_HINTS) else "expense"
    status = "paid" if (tx_type == "income" or any(h in combined for h in PAID_HINTS)) else "pending"

    tx_date = (received_at or "")[:10]
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", tx_date):
        tx_date = dt.date.today().isoformat()

    category = "Transferência/Pix" if "pix" in combined else "Contas/Boletos"
    if any(k in combined for k in ("energia", "luz", "agua", "água", "aluguel", "condominio", "internet")):
        category = "Moradia"
    elif any(k in combined for k in ("netflix", "spotify", "amazon", "assinatura", "streaming")):
        category = "Assinaturas"
    elif tx_type == "income":
        category = "Salário/Renda"

    return {
        "is_financial": True,
        "amount": amount,
        "due_date": due_date,
        "date": tx_date,
        "type": tx_type,
        "status": status,
        "category": category,
        "description": (subject or "Lançamento por e-mail")[:120],
    }


def fetch_recent_emails(
    host: str,
    port: int,
    user: str,
    password: str,
    folder: str = "INBOX",
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Conecta via IMAP SSL e retorna os e-mails mais recentes."""
    if not host or not user or not password:
        raise ValueError("Credenciais IMAP não configuradas.")

    client = imaplib.IMAP4_SSL(host, port, timeout=20)
    try:
        client.login(user, password)
        status_sel, _ = client.select(folder, readonly=True)
        if status_sel != "OK":
            raise RuntimeError(f"Não foi possível abrir a pasta IMAP '{folder}'.")

        status_search, data = client.uid("search", None, "ALL")
        if status_search != "OK" or not data or not data[0]:
            return []

        all_uids = data[0].split()
        recent_uids = list(reversed(all_uids[-limit:]))
        results: list[dict[str, Any]] = []

        for raw_uid in recent_uids:
            uid_str = raw_uid.decode("ascii", errors="ignore")
            status_fetch, msg_data = client.uid("fetch", raw_uid, "(RFC822)")
            if status_fetch != "OK" or not msg_data:
                continue

            raw_bytes: bytes | None = None
            for item in msg_data:
                if isinstance(item, tuple) and len(item) >= 2:
                    raw_bytes = item[1]
                    break
            if not raw_bytes:
                continue

            msg = email.message_from_bytes(raw_bytes)
            sender = decode_mime_str(msg.get("From"))
            subject = decode_mime_str(msg.get("Subject")) or "(Sem assunto)"
            received_at = _parse_email_date(msg.get("Date"))
            body = extract_email_body(msg)
            snippet = re.sub(r"\s+", " ", body).strip()[:220]

            results.append(
                {
                    "uid": uid_str,
                    "folder": folder,
                    "sender": sender[:180],
                    "subject": subject[:220],
                    "snippet": snippet,
                    "body_preview": body[:2000],
                    "received_at": received_at,
                }
            )
        return results
    finally:
        try:
            client.logout()
        except Exception:
            pass


async def fetch_recent_emails_async(
    host: str,
    port: int,
    user: str,
    password: str,
    folder: str = "INBOX",
    limit: int = 25,
) -> list[dict[str, Any]]:
    return await asyncio.to_thread(
        fetch_recent_emails, host, port, user, password, folder, limit
    )
