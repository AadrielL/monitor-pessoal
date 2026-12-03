"""Rotas Financeiras: resumo/score, lançamentos, orçamentos e importador CSV/XLSX/OFX."""

from __future__ import annotations

import datetime as dt
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status as http_status
from pydantic import BaseModel, Field

from ..agents.finance_agent import compute_financial_health
from ..db import get_db, utc_now_iso
from ..security import get_current_user, verify_session
from ..services.importers import import_transactions_file, infer_category

router = APIRouter(prefix="/api/finance", tags=["finance"])


class TransactionCreate(BaseModel):
    type: str = Field(pattern="^(income|expense)$")
    amount: float = Field(gt=0)
    description: str = Field(min_length=1, max_length=160)
    category: str | None = None
    date: str | None = None
    due_date: str | None = None
    status: str = Field(default="paid", pattern="^(paid|pending)$")
    notes: str = ""


class TransactionUpdate(BaseModel):
    type: str | None = Field(default=None, pattern="^(income|expense)$")
    amount: float | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, min_length=1, max_length=160)
    category: str | None = None
    date: str | None = None
    due_date: str | None = None
    status: str | None = Field(default=None, pattern="^(paid|pending)$")
    notes: str | None = None


class BudgetUpsert(BaseModel):
    category: str = Field(min_length=1, max_length=60)
    monthly_limit: float = Field(ge=0)
    scope: str = Field(default="personal", pattern="^(personal|couple)$")


@router.get("/summary")
def get_finance_summary(
    month: str | None = None,
    _: str = Depends(verify_session),
) -> dict:
    with get_db() as conn:
        return compute_financial_health(conn, month)


@router.get("/transactions")
def list_transactions(
    month: str | None = None,
    type: str | None = None,
    status: str | None = Query(default=None),
    status_filter: str | None = Query(default=None),
    category: str | None = None,
    limit: int = 100,
    _: str = Depends(verify_session),
) -> dict:
    clauses: list[str] = []
    params: list[Any] = []
    effective_status = status or status_filter

    if month and month != "all":
        clauses.append("(date LIKE ? OR due_date LIKE ?)")
        params.extend([f"{month}-%", f"{month}-%"])
    if type in {"income", "expense"}:
        clauses.append("type = ?")
        params.append(type)
    if effective_status in {"paid", "pending"}:
        clauses.append("status = ?")
        params.append(effective_status)
    if category and category != "all":
        clauses.append("category = ?")
        params.append(category)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(min(300, max(1, limit)))

    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM transactions
            {where_sql}
            ORDER BY date DESC, id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/transactions", status_code=http_status.HTTP_201_CREATED)
def create_transaction(
    body: TransactionCreate,
    _: str = Depends(verify_session),
) -> dict:
    tx_date = (body.date or dt.date.today().isoformat())[:10]
    category = (body.category or "").strip() or infer_category(body.description, body.type)
    now = utc_now_iso()

    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO transactions
                (type, amount, description, category, date, due_date, status, source, external_id, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'manual', NULL, ?, ?)
            """,
            (
                body.type,
                round(body.amount, 2),
                body.description.strip(),
                category[:60],
                tx_date,
                body.due_date[:10] if body.due_date else None,
                body.status,
                body.notes.strip()[:300],
                now,
            ),
        )
        row = conn.execute("SELECT * FROM transactions WHERE id = ?", (cur.lastrowid,)).fetchone()
    return {"item": dict(row)}


@router.patch("/transactions/{tx_id}")
def update_transaction(
    tx_id: int,
    body: TransactionUpdate,
    _: str = Depends(verify_session),
) -> dict:
    fields: list[str] = []
    params: list[Any] = []
    for col in ("type", "description", "category", "date", "due_date", "status", "notes"):
        val = getattr(body, col)
        if val is not None:
            fields.append(f"{col} = ?")
            params.append(val)
    if body.amount is not None:
        fields.append("amount = ?")
        params.append(round(body.amount, 2))

    if not fields:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail="Nada para atualizar.")

    params.append(tx_id)
    with get_db() as conn:
        cur = conn.execute(f"UPDATE transactions SET {', '.join(fields)} WHERE id = ?", params)
        if cur.rowcount == 0:
            raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="Transação não encontrada.")
        row = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
    return {"item": dict(row)}


@router.delete("/transactions/{tx_id}")
def delete_transaction(tx_id: int, _: str = Depends(verify_session)) -> dict:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="Transação não encontrada.")
    return {"ok": True}


@router.get("/budgets")
def list_budgets(
    scope: str = "personal",
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = 1 if scope == "couple" else int(current_user["id"])
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM budgets WHERE user_id = ? AND scope = ? ORDER BY category ASC",
            (uid, scope),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.put("/budgets")
def upsert_budget(
    body: BudgetUpsert,
    current_user: dict = Depends(get_current_user),
) -> dict:
    now = utc_now_iso()
    cat = body.category.strip()
    uid = 1 if body.scope == "couple" else int(current_user["id"])
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO budgets (user_id, scope, category, monthly_limit, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(category, user_id, scope) DO UPDATE SET monthly_limit = excluded.monthly_limit, updated_at = excluded.updated_at
            """,
            (uid, body.scope, cat, round(body.monthly_limit, 2), now),
        )
        row = conn.execute(
            "SELECT * FROM budgets WHERE category = ? AND user_id = ? AND scope = ?",
            (cat, uid, body.scope),
        ).fetchone()
    return {"item": dict(row)}


@router.post("/import")
async def import_finance_file(
    file: UploadFile = File(...),
    _: str = Depends(verify_session),
) -> dict:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail="Arquivo vazio.")

    parsed = import_transactions_file(file.filename or "arquivo.csv", content)
    items = parsed["items"]
    errors = parsed["errors"]

    imported = 0
    skipped_duplicates = 0
    now = utc_now_iso()

    with get_db() as conn:
        for item in items:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO transactions
                    (type, amount, description, category, date, due_date, status, source, external_id, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["type"],
                    item["amount"],
                    item["description"],
                    item["category"],
                    item["date"],
                    item.get("due_date"),
                    item["status"],
                    item["source"],
                    item["external_id"],
                    item.get("notes", ""),
                    now,
                ),
            )
            if cur.rowcount > 0:
                imported += 1
            else:
                skipped_duplicates += 1

    return {
        "ok": True,
        "filename": file.filename,
        "parsed_total": len(items),
        "imported": imported,
        "skipped_duplicates": skipped_duplicates,
        "errors": errors[:20],
        "preview": items[:10],
    }
