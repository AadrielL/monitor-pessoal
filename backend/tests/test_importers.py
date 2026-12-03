"""Testes unitários dos importadores financeiros (CSV, XLSX, OFX) e parser de e-mail."""

from __future__ import annotations

import datetime as dt
import io

from openpyxl import Workbook

from app.services.email_imap import extract_financial_info
from app.services.importers import (
    import_csv_bytes,
    import_ofx_bytes,
    import_xlsx_bytes,
    parse_br_amount,
    parse_flexible_date,
)


def test_parse_br_amount_variants() -> None:
    assert parse_br_amount("R$ 1.250,50") == 1250.50
    assert parse_br_amount("-49,90") == -49.90
    assert parse_br_amount("(120,00)") == -120.00
    assert parse_br_amount("1250.50") == 1250.50
    assert parse_br_amount("") is None


def test_parse_flexible_date_variants() -> None:
    assert parse_flexible_date("2026-12-02") == "2026-12-02"
    assert parse_flexible_date("02/12/2026") == "2026-12-02"
    assert parse_flexible_date("02/12/26") == "2026-12-02"
    assert parse_flexible_date("20261201120000[-3:BRT]") == "2026-12-01"
    assert parse_flexible_date(dt.date(2026, 12, 2)) == "2026-12-02"


def test_import_csv_br_latin1_and_utf8() -> None:
    csv_text = (
        "Data;Descrição;Valor\n"
        "01/12/2026;Salário Dezembro;R$ 4.500,00\n"
        "02/12/2026;Supermercado São José;-R$ 235,40\n"
        "02/12/2026;Uber Viagem;-28,90\n"
    )
    for encoding in ("utf-8-sig", "latin-1"):
        res = import_csv_bytes(csv_text.encode(encoding), "extrato.csv")
        assert not res["errors"]
        items = res["items"]
        assert len(items) == 3
        assert items[0]["type"] == "income"
        assert items[0]["amount"] == 4500.00
        assert items[0]["category"] == "Salário/Renda"
        assert items[1]["type"] == "expense"
        assert items[1]["amount"] == 235.40
        assert items[1]["category"] == "Alimentação"
        assert items[2]["category"] == "Transporte"


def test_import_xlsx_with_intro_rows() -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(["Relatório Financeiro Pessoal"])
    ws.append(["Gerado automaticamente"])
    ws.append(["Data", "Lançamento", "Entrada", "Saída"])
    ws.append([dt.date(2026, 12, 1), "Freelance API", 1200.0, None])
    ws.append(["02/12/2026", "Netflix Assinatura", None, "55,90"])

    buf = io.BytesIO()
    wb.save(buf)
    wb.close()

    res = import_xlsx_bytes(buf.getvalue(), "planilha.xlsx")
    assert not res["errors"]
    items = res["items"]
    assert len(items) == 2
    assert items[0]["type"] == "income"
    assert items[0]["amount"] == 1200.0
    assert items[1]["type"] == "expense"
    assert items[1]["amount"] == 55.90
    assert items[1]["category"] == "Assinaturas"


def test_import_ofx_sgml_and_xml_deterministic_id() -> None:
    ofx_sgml = """OFXHEADER:100
DATA:OFXSGML
<OFX>
<BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKTRANLIST>
<STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>20261201100000[-3:BRT]
<TRNAMT>-89.90
<FITID>TXN9981
<MEMO>IFOOD RESTAURANTE
</STMTTRN>
<STMTTRN>
<TRNTYPE>CREDIT
<DTPOSTED>20261202
<TRNAMT>1500.00
<FITID>TXN9982
<NAME>PIX RECEBIDO CLIENTE
</STMTTRN>
</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1>
</OFX>"""
    res1 = import_ofx_bytes(ofx_sgml.encode("utf-8"), "banco.ofx")
    assert not res1["errors"]
    assert len(res1["items"]) == 2
    assert res1["items"][0]["external_id"] == "ofx:TXN9981"
    assert res1["items"][0]["type"] == "expense"
    assert res1["items"][0]["category"] == "Alimentação"
    assert res1["items"][1]["type"] == "income"

    ofx_xml = """<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKTRANLIST>
    <STMTTRN>
      <TRNTYPE>DEBIT</TRNTYPE>
      <DTPOSTED>20261202</DTPOSTED>
      <TRNAMT>-120.00</TRNAMT>
      <FITID>XML001</FITID>
      <NAME>Farmacia Popular</NAME>
    </STMTTRN>
    </BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"""
    res2 = import_ofx_bytes(ofx_xml.encode("utf-8"), "banco_xml.ofx")
    assert len(res2["items"]) == 1
    assert res2["items"][0]["external_id"] == "ofx:XML001"
    assert res2["items"][0]["category"] == "Saúde"


def test_extract_financial_info_from_email() -> None:
    boleto = extract_financial_info(
        subject="Sua Fatura Internet Fibra chegou",
        body="Olá! O boleto no valor de R$ 189,90 tem vencimento 15/12/2026.",
        sender="cobranca@provedor.com.br",
        received_at="2026-12-02T10:00:00+00:00",
    )
    assert boleto["is_financial"] is True
    assert boleto["amount"] == 189.90
    assert boleto["due_date"] == "2026-12-15"
    assert boleto["type"] == "expense"
    assert boleto["status"] == "pending"

    pix_in = extract_financial_info(
        subject="Comprovante de Pix recebido",
        body="Você recebeu um Pix de R$ 350,00 de João Silva.",
        sender="notificacoes@banco.com.br",
        received_at="2026-12-02T11:00:00+00:00",
    )
    assert pix_in["is_financial"] is True
    assert pix_in["type"] == "income"
    assert pix_in["status"] == "paid"
    assert pix_in["amount"] == 350.00

    normal = extract_financial_info(
        subject="Convite para meetup de Python",
        body="Nos vemos quinta-feira para conversar sobre FastAPI!",
        sender="comunidade@python.org",
    )
    assert normal["is_financial"] is False
