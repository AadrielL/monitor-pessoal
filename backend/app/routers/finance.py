"""Rotas Financeiras: resumo/score, lançamentos, orçamentos, importador e webhook Nubank/Bancos."""

from __future__ import annotations

import datetime as dt
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status as http_status
from pydantic import BaseModel, Field

from ..agents.finance_agent import compute_financial_health
from ..db import get_db, utc_now_iso
from ..security import get_current_user, verify_webhook_token
from ..services.analytics import transaction_scope_clause
from ..services.bank_notifications import ingest_bank_notification
from ..services.importers import import_transactions_file, infer_category
from .inbox import parse_tolerant_payload

router = APIRouter(tags=["finance"])


class TransactionCreate(BaseModel):
    type: str = Field(pattern="^(income|expense)$")
    amount: float = Field(ge=0)
    description: str = Field(min_length=1, max_length=160)
    category: str | None = None
    date: str | None = None
    due_date: str | None = None
    status: str = Field(default="paid", pattern="^(paid|pending)$")
    scope: str = Field(default="personal", pattern="^(personal|couple)$")
    notes: str = ""
    is_estimated: bool = False
    estimated_min: float | None = Field(default=None, ge=0)
    estimated_max: float | None = Field(default=None, ge=0)
    needs_update_reason: str = ""


class TransactionUpdate(BaseModel):
    type: str | None = Field(default=None, pattern="^(income|expense)$")
    amount: float | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, min_length=1, max_length=160)
    category: str | None = None
    date: str | None = None
    due_date: str | None = None
    status: str | None = Field(default=None, pattern="^(paid|pending)$")
    scope: str | None = Field(default=None, pattern="^(personal|couple)$")
    notes: str | None = None
    is_estimated: bool | None = None
    estimated_min: float | None = Field(default=None, ge=0)
    estimated_max: float | None = Field(default=None, ge=0)
    needs_update_reason: str | None = None


class ResolveEstimateRequest(BaseModel):
    amount: float = Field(gt=0)
    mark_paid: bool = False
    due_date: str | None = None
    notes: str | None = None


class BudgetUpsert(BaseModel):
    category: str = Field(min_length=1, max_length=60)
    monthly_limit: float = Field(ge=0)
    scope: str = Field(default="personal", pattern="^(personal|couple)$")


class BankTestRequest(BaseModel):
    bank: str = "Nubank"
    package: str = "com.nu.production"
    title: str = "Compra aprovada"
    message: str = "Compra de R$ 45,90 aprovada em Padaria Central"
    scope: str = Field(default="personal", pattern="^(personal|couple)$")


@router.post("/api/webhooks/bank-notification")
async def receive_bank_webhook(
    request: Request,
    _: str = Depends(verify_webhook_token),
) -> dict:
    raw_bytes = await request.body()
    content_type = request.headers.get("content-type", "")
    query_dict = {k: v for k, v in request.query_params.items()}
    payload = parse_tolerant_payload(raw_bytes, content_type, query_dict)
    result = ingest_bank_notification(None, payload)
    return {"ok": True, **result}


@router.get("/api/finance/bank-notifications")
def list_bank_notifications(
    limit: int = 50,
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM bank_notifications
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (uid, min(150, max(1, limit))),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/api/finance/test-bank-notification")
def test_bank_notification(
    body: BankTestRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    res = ingest_bank_notification(
        None,
        {
            "user_id": current_user["id"],
            "user_slug": current_user["slug"],
            "package": body.package,
            "bank": body.bank,
            "title": body.title,
            "message": body.message,
            "scope": body.scope,
        },
    )
    return {"ok": True, **res}


@router.get("/api/finance/summary")
def get_finance_summary(
    month: str | None = None,
    scope: str = "all",
    current_user: dict = Depends(get_current_user),
) -> dict:
    with get_db() as conn:
        return compute_financial_health(
            conn,
            year_month=month,
            user_id=int(current_user["id"]),
            scope=scope,
        )


@router.get("/api/finance/transactions")
def list_transactions(
    month: str | None = None,
    type: str | None = None,
    status: str | None = Query(default=None),
    status_filter: str | None = Query(default=None),
    category: str | None = None,
    scope: str = "all",
    limit: int = 100,
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    scope_sql, scope_params = transaction_scope_clause(uid, scope, alias="t")
    clauses: list[str] = [f"({scope_sql})"]
    params: list[Any] = list(scope_params)
    effective_status = status or status_filter

    if month and month != "all":
        clauses.append("(t.date LIKE ? OR t.due_date LIKE ?)")
        params.extend([f"{month}-%", f"{month}-%"])
    if type in {"income", "expense"}:
        clauses.append("t.type = ?")
        params.append(type)
    if effective_status in {"paid", "pending"}:
        clauses.append("t.status = ?")
        params.append(effective_status)
    if category and category != "all":
        clauses.append("t.category = ?")
        params.append(category)

    where_sql = f"WHERE {' AND '.join(clauses)}"
    params.append(min(300, max(1, limit)))

    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT t.*, COALESCE(u.nickname, 'Adriel') AS author_name
            FROM transactions t
            LEFT JOIN users u ON u.id = t.user_id
            {where_sql}
            ORDER BY t.date DESC, t.id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/api/finance/transactions", status_code=http_status.HTTP_201_CREATED)
def create_transaction(
    body: TransactionCreate,
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    tx_date = (body.date or dt.date.today().isoformat())[:10]
    category = (body.category or "").strip() or infer_category(body.description, body.type)
    now = utc_now_iso()

    effective_amount = float(body.amount or 0.0)
    if body.is_estimated:
        if effective_amount <= 0:
            if (
                body.estimated_min is not None
                and body.estimated_max is not None
                and body.estimated_max >= body.estimated_min
            ):
                effective_amount = round((body.estimated_min + body.estimated_max) / 2.0, 2)
            elif body.estimated_max is not None and body.estimated_max > 0:
                effective_amount = round(body.estimated_max, 2)
            elif body.estimated_min is not None and body.estimated_min > 0:
                effective_amount = round(body.estimated_min, 2)
            else:
                effective_amount = 300.0
    elif effective_amount <= 0:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Informe um valor maior que zero para lançamentos confirmados.",
        )

    effective_status = "pending" if body.is_estimated else body.status
    due_val = (body.due_date[:10] if body.due_date else (tx_date if body.is_estimated else None))

    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO transactions
                (user_id, scope, type, amount, description, category, date, due_date,
                 status, source, external_id, notes, is_estimated, estimated_min,
                 estimated_max, needs_update_reason, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'manual', NULL, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                body.scope,
                body.type,
                round(effective_amount, 2),
                body.description.strip(),
                category[:60],
                tx_date,
                due_val,
                effective_status,
                body.notes.strip()[:300],
                1 if body.is_estimated else 0,
                round(body.estimated_min, 2) if body.estimated_min is not None else None,
                round(body.estimated_max, 2) if body.estimated_max is not None else None,
                body.needs_update_reason.strip()[:240],
                now,
            ),
        )
        row = conn.execute(
            """
            SELECT t.*, COALESCE(u.nickname, 'Adriel') AS author_name
            FROM transactions t LEFT JOIN users u ON u.id = t.user_id
            WHERE t.id = ?
            """,
            (cur.lastrowid,),
        ).fetchone()
    return {"item": dict(row)}


@router.patch("/api/finance/transactions/{tx_id}")
def update_transaction(
    tx_id: int,
    body: TransactionUpdate,
    _: dict = Depends(get_current_user),
) -> dict:
    fields: list[str] = []
    params: list[Any] = []
    for col in ("type", "description", "category", "date", "due_date", "status", "scope", "notes", "needs_update_reason"):
        val = getattr(body, col)
        if val is not None:
            fields.append(f"{col} = ?")
            params.append(val)
    if body.amount is not None:
        fields.append("amount = ?")
        params.append(round(body.amount, 2))
    if body.is_estimated is not None:
        fields.append("is_estimated = ?")
        params.append(1 if body.is_estimated else 0)
    if body.estimated_min is not None:
        fields.append("estimated_min = ?")
        params.append(round(body.estimated_min, 2))
    if body.estimated_max is not None:
        fields.append("estimated_max = ?")
        params.append(round(body.estimated_max, 2))

    if not fields:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail="Nada para atualizar.")

    params.append(tx_id)
    with get_db() as conn:
        cur = conn.execute(f"UPDATE transactions SET {', '.join(fields)} WHERE id = ?", params)
        if cur.rowcount == 0:
            raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="Transação não encontrada.")
        row = conn.execute(
            """
            SELECT t.*, COALESCE(u.nickname, 'Adriel') AS author_name
            FROM transactions t LEFT JOIN users u ON u.id = t.user_id
            WHERE t.id = ?
            """,
            (tx_id,),
        ).fetchone()
    return {"item": dict(row)}


@router.get("/api/finance/estimated")
def list_estimated_transactions(
    scope: str = "personal",
    current_user: dict = Depends(get_current_user),
) -> dict:
    uid = int(current_user["id"])
    scope_sql, scope_params = transaction_scope_clause(uid, scope, alias="t")
    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT t.*, COALESCE(u.nickname, 'Adriel') AS author_name
            FROM transactions t
            LEFT JOIN users u ON u.id = t.user_id
            WHERE ({scope_sql}) AND t.is_estimated = 1 AND t.status = 'pending'
            ORDER BY COALESCE(t.due_date, t.date) ASC, t.id DESC
            """,
            scope_params,
        ).fetchall()
    items = [dict(r) for r in rows]
    return {
        "items": items,
        "count": len(items),
        "total_estimated": round(sum(float(it.get("amount") or 0.0) for it in items), 2),
    }


@router.post("/api/finance/transactions/{tx_id}/resolve-estimate")
def resolve_estimated_transaction(
    tx_id: int,
    body: ResolveEstimateRequest,
    _: dict = Depends(get_current_user),
) -> dict:
    now = utc_now_iso()
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="Débito não encontrado.")

        new_status = "paid" if body.mark_paid else str(existing["status"])
        new_due = body.due_date[:10] if body.due_date else existing["due_date"]
        new_notes = body.notes.strip()[:300] if body.notes is not None else existing["notes"]

        conn.execute(
            """
            UPDATE transactions
            SET amount = ?,
                is_estimated = 0,
                estimated_min = NULL,
                estimated_max = NULL,
                needs_update_reason = '',
                status = ?,
                due_date = ?,
                notes = ?
            WHERE id = ?
            """,
            (round(body.amount, 2), new_status, new_due, new_notes, tx_id),
        )
        conn.execute(
            """
            UPDATE assistant_memories
            SET status = 'resolved', updated_at = ?
            WHERE related_tx_id = ? AND status = 'active'
            """,
            (now, tx_id),
        )
        row = conn.execute(
            """
            SELECT t.*, COALESCE(u.nickname, 'Adriel') AS author_name
            FROM transactions t LEFT JOIN users u ON u.id = t.user_id
            WHERE t.id = ?
            """,
            (tx_id,),
        ).fetchone()
    return {"ok": True, "item": dict(row)}


@router.delete("/api/finance/transactions/{tx_id}")
def delete_transaction(tx_id: int, _: dict = Depends(get_current_user)) -> dict:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="Transação não encontrada.")
    return {"ok": True}


@router.get("/api/finance/budgets")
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


@router.put("/api/finance/budgets")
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


@router.post("/api/finance/import")
async def import_finance_file(
    file: UploadFile = File(...),
    scope: str = "personal",
    current_user: dict = Depends(get_current_user),
) -> dict:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail="Arquivo vazio.")

    parsed = import_transactions_file(file.filename or "arquivo.csv", content)
    items = parsed["items"]
    errors = parsed["errors"]

    uid = int(current_user["id"])
    eff_scope = scope if scope in {"personal", "couple"} else "personal"
    imported = 0
    skipped_duplicates = 0
    now = utc_now_iso()

    with get_db() as conn:
        for item in items:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO transactions
                    (user_id, scope, type, amount, description, category, date, due_date,
                     status, source, external_id, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    eff_scope,
                    item["type"],
                    item["amount"],
                    item["description"],
                    item["category"],
                    item["date"],
                    item.get("due_date"),
                    item["status"],
                    item["source"],
                    f"{uid}:{item['external_id']}",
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
