"""Importadores financeiros para CSV, Excel (.xlsx) e extratos bancários OFX."""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import re
import unicodedata
import xml.etree.ElementTree as ET
from typing import Any

from openpyxl import load_workbook


def _norm_header(text: Any) -> str:
    raw = str(text or "").strip().lower()
    raw = unicodedata.normalize("NFKD", raw)
    raw = "".join(ch for ch in raw if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", raw).strip()


def parse_br_amount(raw: Any) -> float | None:
    """Converte strings monetárias BR/US ('R$ 1.250,50', '(49,90)', '-19.90') em float."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw)

    s = str(raw).strip()
    if not s:
        return None

    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1].strip()
    if "-" in s:
        negative = True

    s = re.sub(r"[R$\s+]", "", s, flags=re.IGNORECASE).replace("-", "")
    if not s:
        return None

    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts[-1]) <= 2:
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    else:
        # Só ponto: se houver múltiplos pontos ou 3 dígitos após ponto, tratar como milhar
        if s.count(".") > 1:
            s = s.replace(".", "")

    try:
        val = float(s)
        return -abs(val) if negative else val
    except ValueError:
        return None


def parse_flexible_date(raw: Any) -> str | None:
    """Converte datas flexíveis (ISO, DD/MM/YYYY, DD/MM/YY, OFX YYYYMMDD, datetime) para YYYY-MM-DD."""
    if raw is None:
        return None
    if isinstance(raw, dt.datetime):
        return raw.date().isoformat()
    if isinstance(raw, dt.date):
        return raw.isoformat()

    s = str(raw).strip()
    if not s:
        return None

    # OFX YYYYMMDD ou YYYYMMDDHHMMSS
    ofx_m = re.match(r"^(\d{4})(\d{2})(\d{2})", s)
    if ofx_m:
        try:
            return dt.date(int(ofx_m.group(1)), int(ofx_m.group(2)), int(ofx_m.group(3))).isoformat()
        except ValueError:
            pass

    iso_m = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if iso_m:
        try:
            return dt.date(int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3))).isoformat()
        except ValueError:
            pass

    br_m = re.match(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})", s)
    if br_m:
        day, month, year = int(br_m.group(1)), int(br_m.group(2)), int(br_m.group(3))
        if year < 100:
            year += 2000
        try:
            return dt.date(year, month, day).isoformat()
        except ValueError:
            pass

    return None


CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("Alimentação", ("ifood", "restaurante", "mercado", "supermercado", "padaria", "lanche", "burger", "pizza", "cafe", "café", "acougue", "açougue")),
    ("Transporte", ("uber", "99", "combustivel", "combustível", "gasolina", "posto", "estacionamento", "pedagio", "pedágio", "onibus", "ônibus", "passagem")),
    ("Moradia", ("aluguel", "condominio", "condomínio", "energia", "luz", "equatorial", "enel", "agua", "água", "saneamento", "internet", "claro", "vivo", "tim")),
    ("Saúde", ("farmacia", "farmácia", "drogaria", "medico", "médico", "consulta", "exame", "plano de saude", "unimed", "dentista")),
    ("Educação", ("curso", "faculdade", "livro", "udemy", "alura", "mensalidade", "escola")),
    ("Assinaturas", ("netflix", "spotify", "amazon", "prime", "youtube", "icloud", "google one", "chatgpt", "assinatura")),
    ("Lazer", ("cinema", "teatro", "ingresso", "show", "steam", "playstation", "xbox", "jogo", "bar", "viagem")),
    ("Salário/Renda", ("salario", "salário", "prolabore", "freelance", "dividendos", "rendimento", "reembolso", "pagamento recebido")),
    ("Transferência/Pix", ("pix", "ted", "doc", "transferencia", "transferência")),
    ("Compras", ("mercado livre", "shopee", "shein", "magalu", "kabum", "amazon", "loja")),
]


def infer_category(description: str, tx_type: str = "expense") -> str:
    low = (description or "").lower()
    for category, keywords in CATEGORY_RULES:
        if any(kw in low for kw in keywords):
            return category
    if tx_type == "income":
        return "Salário/Renda"
    return "Outros"


def _make_external_id(prefix: str, date_str: str, amount: float, description: str, unique_hint: str = "") -> str:
    raw = f"{prefix}|{date_str}|{amount:.2f}|{description.strip().lower()}|{unique_hint}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]
    return f"{prefix}:{digest}"


def _detect_csv_text(content: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def _find_col(headers: list[str], candidates: tuple[str, ...]) -> int | None:
    normed = [_norm_header(h) for h in headers]
    for cand in candidates:
        for idx, name in enumerate(normed):
            if name == cand:
                return idx
    for cand in candidates:
        for idx, name in enumerate(normed):
            if cand in name:
                return idx
    return None


def _rows_to_transactions(
    headers: list[str],
    rows: list[list[Any]],
    source_prefix: str,
) -> dict[str, Any]:
    date_idx = _find_col(headers, ("data", "date", "dt", "vencimento", "dia"))
    desc_idx = _find_col(headers, ("descricao", "historico", "lancamento", "titulo", "estabelecimento", "memo", "description", "nome"))
    amount_idx = _find_col(headers, ("valor", "amount", "quantia", "total", "value"))
    in_idx = _find_col(headers, ("entrada", "entradas", "credito", "receita"))
    out_idx = _find_col(headers, ("saida", "saidas", "debito", "despesa"))
    type_idx = _find_col(headers, ("tipo", "type", "natureza"))
    cat_idx = _find_col(headers, ("categoria", "category"))
    status_idx = _find_col(headers, ("status", "situacao"))

    if date_idx is None or (amount_idx is None and in_idx is None and out_idx is None):
        return {
            "items": [],
            "errors": ["Cabeçalho não reconhecido. Esperado ao menos colunas de Data e Valor."],
        }

    items: list[dict[str, Any]] = []
    errors: list[str] = []

    for row_num, row in enumerate(rows, start=2):
        if not any(str(c or "").strip() for c in row):
            continue

        def cell(idx: int | None) -> Any:
            return row[idx] if idx is not None and idx < len(row) else None

        date_str = parse_flexible_date(cell(date_idx))
        if not date_str:
            errors.append(f"Linha {row_num}: data inválida '{cell(date_idx)}'")
            continue

        raw_desc = str(cell(desc_idx) or "").strip() or "Lançamento importado"
        tx_type = "expense"
        amount_val: float | None = None

        if amount_idx is not None:
            parsed = parse_br_amount(cell(amount_idx))
            if parsed is None or parsed == 0:
                errors.append(f"Linha {row_num}: valor inválido '{cell(amount_idx)}'")
                continue
            raw_type = _norm_header(cell(type_idx))
            if raw_type in {"receita", "entrada", "credito", "income", "c"}:
                tx_type = "income"
            elif raw_type in {"despesa", "saida", "debito", "expense", "d"}:
                tx_type = "expense"
            else:
                tx_type = "income" if parsed > 0 else "expense"
            amount_val = abs(parsed)
        else:
            in_val = parse_br_amount(cell(in_idx)) or 0.0
            out_val = parse_br_amount(cell(out_idx)) or 0.0
            if in_val > 0:
                tx_type = "income"
                amount_val = abs(in_val)
            elif out_val != 0:
                tx_type = "expense"
                amount_val = abs(out_val)
            else:
                errors.append(f"Linha {row_num}: sem valor em Entrada/Saída")
                continue

        raw_cat = str(cell(cat_idx) or "").strip()
        category = raw_cat if raw_cat else infer_category(raw_desc, tx_type)
        raw_status = _norm_header(cell(status_idx))
        tx_status = "pending" if raw_status in {"pendente", "pending", "em aberto", "aberto"} else "paid"

        items.append(
            {
                "type": tx_type,
                "amount": round(float(amount_val), 2),
                "description": raw_desc[:160],
                "category": category[:60],
                "date": date_str,
                "due_date": date_str if tx_status == "pending" else None,
                "status": tx_status,
                "source": source_prefix,
                "external_id": _make_external_id(source_prefix, date_str, float(amount_val), raw_desc, f"{tx_type}:{row_num}"),
                "notes": "",
            }
        )

    return {"items": items, "errors": errors}


def import_csv_bytes(content: bytes, filename: str = "extrato.csv") -> dict[str, Any]:
    text = _detect_csv_text(content)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return {"items": [], "errors": ["Arquivo CSV vazio."]}

    sample = "\n".join(lines[:10])
    delimiter = ";"
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        if sample.count(";") >= sample.count(","):
            delimiter = ";"
        elif sample.count("\t") > 0:
            delimiter = "\t"
        else:
            delimiter = ","

    reader = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    header_idx = 0
    for idx, row in enumerate(reader[:10]):
        joined = " ".join(_norm_header(c) for c in row)
        if ("data" in joined or "date" in joined) and (
            "valor" in joined or "amount" in joined or "entrada" in joined or "saida" in joined
        ):
            header_idx = idx
            break

    headers = reader[header_idx]
    rows = reader[header_idx + 1 :]
    return _rows_to_transactions(headers, rows, "import_csv")


def import_xlsx_bytes(content: bytes, filename: str = "planilha.xlsx") -> dict[str, Any]:
    wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    try:
        ws = wb.active
        all_rows = [list(row) for row in ws.iter_rows(values_only=True)]
    finally:
        wb.close()

    if not all_rows:
        return {"items": [], "errors": ["Planilha Excel vazia."]}

    header_idx = 0
    for idx, row in enumerate(all_rows[:15]):
        joined = " ".join(_norm_header(c) for c in row)
        if ("data" in joined or "date" in joined) and (
            "valor" in joined or "amount" in joined or "entrada" in joined or "saida" in joined
        ):
            header_idx = idx
            break

    headers = [str(c or "").strip() for c in all_rows[header_idx]]
    rows = all_rows[header_idx + 1 :]
    return _rows_to_transactions(headers, rows, "import_xlsx")


def _extract_ofx_tag(block: str, tag: str) -> str:
    # Suporta XML (<TAG>val</TAG>) e SGML OFX 1.x (<TAG>val\n)
    m = re.search(rf"<{tag}>([^<\r\n]+)", block, flags=re.IGNORECASE)
    return m.group(1).strip() if m else ""


def import_ofx_bytes(content: bytes, filename: str = "extrato.ofx") -> dict[str, Any]:
    text = _detect_csv_text(content)
    items: list[dict[str, Any]] = []
    errors: list[str] = []

    # Tenta blocos <STMTTRN>...</STMTTRN> (ou até o próximo <STMTTRN> em SGML sem fechamento)
    if "</STMTTRN>" in text.upper():
        blocks = re.findall(r"<STMTTRN>(.*?)</STMTTRN>", text, flags=re.IGNORECASE | re.DOTALL)
    else:
        parts = re.split(r"<STMTTRN>", text, flags=re.IGNORECASE)[1:]
        blocks = [re.split(r"</BANKTRANLIST>|</STMTTRN>", p, flags=re.IGNORECASE)[0] for p in parts]

    if not blocks and "<OFX>" in text.upper():
        # Fallback XML puro caso tenha namespace ou formato estrito
        try:
            xml_start = text.upper().find("<OFX>")
            root = ET.fromstring(text[xml_start:])
            for elem in root.iter():
                if elem.tag.upper().endswith("STMTTRN"):
                    blocks.append(ET.tostring(elem, encoding="unicode"))
        except ET.ParseError:
            pass

    if not blocks:
        return {"items": [], "errors": ["Nenhuma transação <STMTTRN> encontrada no arquivo OFX."]}

    for idx, block in enumerate(blocks, start=1):
        trntype = _extract_ofx_tag(block, "TRNTYPE").upper()
        dtposted = _extract_ofx_tag(block, "DTPOSTED")
        trnamt = _extract_ofx_tag(block, "TRNAMT")
        fitid = _extract_ofx_tag(block, "FITID")
        name = _extract_ofx_tag(block, "NAME")
        memo = _extract_ofx_tag(block, "MEMO")

        date_str = parse_flexible_date(dtposted)
        amount = parse_br_amount(trnamt)
        if not date_str or amount is None or amount == 0:
            errors.append(f"Transação OFX #{idx}: data ou valor inválido.")
            continue

        description = " - ".join(p for p in (name, memo) if p and p != name) or name or memo or "Movimentação OFX"
        if name and memo and name.lower() != memo.lower():
            description = f"{name} ({memo})"
        elif name or memo:
            description = name or memo

        tx_type = "income" if (amount > 0 or trntype in {"CREDIT", "DEP", "DIRECTDEP"}) and amount >= 0 else "expense"
        if amount < 0:
            tx_type = "expense"

        ext_id = f"ofx:{fitid}" if fitid else _make_external_id("import_ofx", date_str, abs(amount), description, str(idx))
        items.append(
            {
                "type": tx_type,
                "amount": round(abs(float(amount)), 2),
                "description": description[:160],
                "category": infer_category(description, tx_type),
                "date": date_str,
                "due_date": None,
                "status": "paid",
                "source": "import_ofx",
                "external_id": ext_id,
                "notes": f"OFX {trntype}".strip(),
            }
        )

    return {"items": items, "errors": errors}


def import_transactions_file(filename: str, content: bytes) -> dict[str, Any]:
    lower = (filename or "").lower()
    if lower.endswith(".csv"):
        return import_csv_bytes(content, filename)
    if lower.endswith(".xlsx"):
        return import_xlsx_bytes(content, filename)
    if lower.endswith(".ofx") or lower.endswith(".qfx"):
        return import_ofx_bytes(content, filename)
    return {
        "items": [],
        "errors": ["Formato não suportado. Envie arquivos .csv, .xlsx ou .ofx."],
    }
