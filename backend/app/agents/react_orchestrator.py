"""Orquestrador ReAct (Reason + Act) com Ferramentas Financeiras, Débitos Estimados e Aprovação Humana."""

from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
import time
import unicodedata
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from ..ai.prompt_engine import (
    build_adaptive_system_prompt,
    evolve_user_persona,
    index_chat_message_fts,
    index_memory_fts,
    maybe_roll_conversation_summary,
)
from ..ai.router import HybridAIRouter
from ..config import get_settings
from ..db import get_db, utc_now_iso
from ..services.analytics import build_charts_payload
from ..services.importers import infer_category, parse_br_amount
from .finance_agent import compute_financial_health
from .orchestrator import PRIVATE_CHAT_KEYWORDS
from .tasks_agent import build_agenda_snapshot


def _norm(text: str) -> str:
    n = unicodedata.normalize("NFKD", (text or "").strip().lower())
    n = "".join(ch for ch in n if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", n).strip()


def _clean_for_speech(text: str) -> str:
    cleaned = re.sub(r"[#*`_>]+", "", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_first_amount(norm_text: str) -> float | None:
    m = re.search(r"(?:r\$\s*)?(\d{1,3}(?:\.\d{3})*(?:,\d{1,2})|\d+(?:[.,]\d{1,2})?)", norm_text)
    if not m:
        return None
    val = parse_br_amount(m.group(1))
    if val is None or val <= 0:
        return None
    return round(val, 2)


def _estimate_debt_scenario(norm_text: str, raw_text: str) -> dict[str, Any]:
    if any(k in norm_text for k in ("apreendid", "apreensao", "guincho", "patio", "blitz")):
        vehicle = "Moto" if "moto" in norm_text else ("Carro" if "carro" in norm_text else "Veículo")
        return {
            "description": f"Regularização / {vehicle} apreendida (guincho e pátio)",
            "category": "Transporte",
            "estimated_min": 350.0,
            "estimated_max": 1200.0,
            "amount": 650.0,
            "reason": f"{vehicle} apreendida — confirmar taxas reais de guincho, diárias do pátio e débitos.",
            "task_title": f"Confirmar valor real e regularizar {vehicle.lower()} apreendida",
        }
    if any(k in norm_text for k in ("multa", "ipva", "licenciamento", "detran")):
        return {
            "description": "Multa / regularização veicular pendente",
            "category": "Transporte",
            "estimated_min": 130.0,
            "estimated_max": 880.0,
            "amount": 293.47,
            "reason": "Consultar valor exato no aplicativo/DETRAN para atualizar lançamento.",
            "task_title": "Conferir valor real da multa/licenciamento",
        }
    if any(k in norm_text for k in ("oficina", "mecanico", "conserto", "manutencao", "peca")):
        return {
            "description": "Manutenção / conserto pendente",
            "category": "Transporte" if any(v in norm_text for v in ("moto", "carro", "pneu", "oleo")) else "Moradia",
            "estimated_min": 200.0,
            "estimated_max": 850.0,
            "amount": 400.0,
            "reason": "Confirmar orçamento final com a oficina/prestador.",
            "task_title": "Confirmar orçamento real do conserto",
        }
    if any(k in norm_text for k in ("medic", "exame", "remedio", "dentista", "hospital", "clinica")):
        return {
            "description": "Despesa de saúde pendente",
            "category": "Saúde",
            "estimated_min": 120.0,
            "estimated_max": 600.0,
            "amount": 250.0,
            "reason": "Confirmar valor final de consulta, exame ou medicação.",
            "task_title": "Atualizar valor real da despesa médica",
        }

    snippet = raw_text.strip()[:70] or "Débito pendente"
    return {
        "description": f"Débito pendente: {snippet}",
        "category": infer_category(raw_text, "expense"),
        "estimated_min": 150.0,
        "estimated_max": 600.0,
        "amount": 300.0,
        "reason": "Valor inicial estimado — atualizar assim que souber o valor real.",
        "task_title": f"Confirmar valor real: {snippet[:60]}",
    }


def _row_to_proposal(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    try:
        item["payload"] = json.loads(item.get("payload_json") or "{}")
    except json.JSONDecodeError:
        item["payload"] = {}
    try:
        item["result"] = json.loads(item.get("result_json") or "{}")
    except json.JSONDecodeError:
        item["result"] = {}
    return item


def tool_get_financial_overview(conn: sqlite3.Connection, uid: int, scope: str) -> dict[str, Any]:
    return compute_financial_health(conn, user_id=uid, scope=scope)


def tool_list_estimated_debts(conn: sqlite3.Connection, uid: int, scope: str) -> list[dict[str, Any]]:
    fin = compute_financial_health(conn, user_id=uid, scope=scope)
    return list(fin["estimated_items"])


def tool_simulate_financial_aval(
    conn: sqlite3.Connection,
    uid: int,
    scope: str,
    extra_expense: float = 0.0,
) -> dict[str, Any]:
    fin = compute_financial_health(conn, user_id=uid, scope=scope)
    current_balance = float(fin["balance"])
    projected_balance = float(fin["projected_balance"])
    extra = round(max(0.0, float(extra_expense or 0.0)), 2)
    projected_after_extra = round(projected_balance - extra, 2)
    estimated_items = list(fin["estimated_items"])
    estimated_count = int(fin["estimated_count"])
    estimated_total = float(fin["estimated_total"])

    warnings: list[dict[str, Any]] = []
    suggestions: list[str] = []

    for est in estimated_items:
        min_v = est.get("estimated_min")
        max_v = est.get("estimated_max")
        faixa = (
            f" (faixa estimada R$ {min_v:.2f}–R$ {max_v:.2f})"
            if min_v is not None and max_v is not None
            else ""
        )
        warnings.append(
            {
                "level": "warning",
                "tx_id": est["id"],
                "title": f"Débito estimado em amarelo: {est['description']}",
                "detail": f"Provisório de R$ {float(est['amount']):.2f}{faixa}. Já sabe o valor real para atualizarmos?",
            }
        )

    if fin["overdue_count"] > 0:
        warnings.append(
            {
                "level": "danger",
                "tx_id": None,
                "title": f"{fin['overdue_count']} conta(s) em atraso",
                "detail": f"Total vencido de R$ {fin['overdue_total']:.2f}. Priorize regularizar antes de novos gastos.",
            }
        )

    over_cats = [c for c in fin["categories"] if c.get("over_budget")]
    if over_cats:
        names = ", ".join(c["category"] for c in over_cats[:3])
        warnings.append(
            {
                "level": "warning",
                "tx_id": None,
                "title": f"Orçamento estourado em {len(over_cats)} categoria(s)",
                "detail": f"Categorias acima do limite: {names}.",
            }
        )

    if projected_after_extra < 0 or fin["overdue_count"] >= 2 or fin["score"] < 40:
        verdict = "vermelho"
        verdict_label = "Segurar gastos agora"
    elif (
        estimated_count > 0
        or fin["overdue_count"] > 0
        or fin["due_7d_count"] > 0
        or (fin["income_paid"] > 0 and projected_after_extra < fin["income_paid"] * 0.15)
        or fin["score"] < 65
    ):
        verdict = "amarelo"
        verdict_label = "Atenção / Cautela"
    else:
        verdict = "verde"
        verdict_label = "Liberado com tranquilidade"

    if estimated_count > 0:
        suggestions.append(
            f"Atualize os {estimated_count} débito(s) em amarelo assim que tiver o valor exato para seu saldo previsto ficar 100% preciso."
        )
    if over_cats:
        top_over = over_cats[0]
        suggestions.append(
            f"Segure gastos em {top_over['category']} (já em R$ {top_over['spent']:.2f} de R$ {top_over['limit']:.2f})."
        )
    if extra > 0 and projected_after_extra < 0:
        suggestions.append(
            f"Com esse gasto extra de R$ {extra:.2f}, seu saldo previsto fica negativo em R$ {projected_after_extra:.2f}. Considere adiar ou parcelar."
        )
    elif not suggestions:
        if verdict == "vermelho":
            suggestions.append(
                "Saldo previsto negativo ou apertado — segure gastos não essenciais até equilibrar o caixa."
            )
        elif verdict == "amarelo":
            suggestions.append(
                "Mantenha cautela nos gastos até confirmar vencimentos e estimativas do período."
            )
        else:
            suggestions.append("Fluxo sob controle no período! Aproveite para reforçar seus objetivos/sonhos.")

    return {
        "verdict": verdict,
        "verdict_label": verdict_label,
        "score": fin["score"],
        "health_label": fin["health_label"],
        "income_paid": fin["income_paid"],
        "expense_paid": fin["expense_paid"],
        "current_balance": current_balance,
        "pending_confirmed_total": fin["pending_confirmed_total"],
        "estimated_count": estimated_count,
        "estimated_total": estimated_total,
        "estimated_items": estimated_items,
        "projected_balance": projected_balance,
        "extra_expense": extra,
        "projected_after_extra": projected_after_extra,
        "overdue_count": fin["overdue_count"],
        "due_7d_count": fin["due_7d_count"],
        "warnings": warnings,
        "suggestions": suggestions,
    }


def tool_propose_create_transaction(
    conn: sqlite3.Connection,
    uid: int,
    scope: str,
    tx_data: dict[str, Any],
    title: str,
    summary: str,
) -> dict[str, Any]:
    now = utc_now_iso()
    payload = {
        "type": tx_data.get("type", "expense"),
        "amount": round(float(tx_data.get("amount") or 0.0), 2),
        "description": str(tx_data.get("description") or "Débito pendente")[:160],
        "category": str(tx_data.get("category") or "Outros")[:60],
        "date": str(tx_data.get("date") or dt.date.today().isoformat())[:10],
        "due_date": tx_data.get("due_date"),
        "status": tx_data.get("status", "pending"),
        "scope": scope,
        "notes": str(tx_data.get("notes") or "")[:300],
        "is_estimated": bool(tx_data.get("is_estimated", False)),
        "estimated_min": tx_data.get("estimated_min"),
        "estimated_max": tx_data.get("estimated_max"),
        "needs_update_reason": str(tx_data.get("needs_update_reason") or "")[:240],
    }
    cur = conn.execute(
        """
        INSERT INTO assistant_proposals
            (user_id, scope, action_type, title, summary, payload_json, status, created_at)
        VALUES (?, ?, 'create_transaction', ?, ?, ?, 'pending', ?)
        """,
        (uid, scope, title[:180], summary[:400], json.dumps(payload, ensure_ascii=False), now),
    )
    row = conn.execute("SELECT * FROM assistant_proposals WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _row_to_proposal(row)


def tool_propose_update_estimate(
    conn: sqlite3.Connection,
    uid: int,
    scope: str,
    tx_row: dict[str, Any],
    new_amount: float,
    mark_paid: bool = False,
    notes: str = "",
) -> dict[str, Any]:
    now = utc_now_iso()
    payload = {
        "tx_id": int(tx_row["id"]),
        "description": tx_row["description"],
        "old_amount": round(float(tx_row["amount"] or 0.0), 2),
        "amount": round(float(new_amount), 2),
        "mark_paid": bool(mark_paid),
        "is_estimated": False,
        "notes": notes[:300] or tx_row.get("notes", ""),
    }
    title = f"Atualizar débito '{tx_row['description'][:60]}' para R$ {payload['amount']:.2f}"
    summary = (
        f"Substitui estimativa anterior de R$ {payload['old_amount']:.2f} pelo valor real "
        f"e remove o alerta amarelo."
    )
    cur = conn.execute(
        """
        INSERT INTO assistant_proposals
            (user_id, scope, action_type, title, summary, payload_json, status, created_at)
        VALUES (?, ?, 'resolve_estimate', ?, ?, ?, 'pending', ?)
        """,
        (uid, scope, title[:180], summary[:400], json.dumps(payload, ensure_ascii=False), now),
    )
    row = conn.execute("SELECT * FROM assistant_proposals WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _row_to_proposal(row)


def tool_propose_create_task(
    conn: sqlite3.Connection,
    uid: int,
    scope: str,
    title: str,
    due_date: str | None = None,
    priority: str = "alta",
    description: str = "",
) -> dict[str, Any]:
    now = utc_now_iso()
    eff_due = due_date or dt.date.today().isoformat()
    payload = {
        "title": title[:180],
        "description": description[:300],
        "due_date": eff_due,
        "priority": priority if priority in {"alta", "media", "baixa"} else "alta",
        "category": "financeiro",
        "scope": scope,
    }
    cur = conn.execute(
        """
        INSERT INTO assistant_proposals
            (user_id, scope, action_type, title, summary, payload_json, status, created_at)
        VALUES (?, ?, 'create_task', ?, ?, ?, 'pending', ?)
        """,
        (
            uid,
            scope,
            f"Criar lembrete: {title[:140]}",
            f"Lembrete com prazo em {eff_due} ({priority}).",
            json.dumps(payload, ensure_ascii=False),
            now,
        ),
    )
    row = conn.execute("SELECT * FROM assistant_proposals WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _row_to_proposal(row)


def tool_propose_contribute_goal(
    conn: sqlite3.Connection,
    uid: int,
    scope: str,
    goal_row: dict[str, Any],
    amount: float,
    note: str = "",
) -> dict[str, Any]:
    now = utc_now_iso()
    clean_amt = round(max(0.0, float(amount)), 2)
    payload = {
        "goal_id": int(goal_row["id"]),
        "title": str(goal_row["title"])[:160],
        "amount": clean_amt,
        "note": (note or "Aporte por comando de voz")[:180],
        "scope": scope,
    }
    title = f"Aportar R$ {clean_amt:.2f} na meta '{payload['title'][:60]}'"
    summary = f"Soma R$ {clean_amt:.2f} ao objetivo '{payload['title']}' após confirmação."
    cur = conn.execute(
        """
        INSERT INTO assistant_proposals
            (user_id, scope, action_type, title, summary, payload_json, status, created_at)
        VALUES (?, ?, 'contribute_goal', ?, ?, ?, 'pending', ?)
        """,
        (uid, scope, title[:180], summary[:400], json.dumps(payload, ensure_ascii=False), now),
    )
    row = conn.execute("SELECT * FROM assistant_proposals WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _row_to_proposal(row)


def tool_save_memory(
    conn: sqlite3.Connection,
    uid: int,
    scope: str,
    topic: str,
    content: str,
    importance: str = "alta",
    related_tx_id: int | None = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    clean_content = content.strip()[:300]
    existing = conn.execute(
        "SELECT * FROM assistant_memories WHERE user_id = ? AND content = ? AND status = 'active'",
        (uid, clean_content),
    ).fetchone()
    if existing:
        conn.execute("UPDATE assistant_memories SET updated_at = ? WHERE id = ?", (now, existing["id"]))
        return dict(existing)

    cur = conn.execute(
        """
        INSERT INTO assistant_memories
            (user_id, scope, topic, content, importance, related_tx_id, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?)
        """,
        (
            uid,
            scope,
            topic[:60],
            clean_content,
            importance if importance in {"alta", "media", "baixa"} else "media",
            related_tx_id,
            now,
            now,
        ),
    )
    row = conn.execute("SELECT * FROM assistant_memories WHERE id = ?", (cur.lastrowid,)).fetchone()
    index_memory_fts(conn, int(row["id"]), uid, clean_content)
    return dict(row)


def tool_search_memories(conn: sqlite3.Connection, uid: int, query: str = "") -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT * FROM assistant_memories
        WHERE user_id = ? AND status = 'active'
        ORDER BY CASE importance WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END, id DESC
        LIMIT 12
        """,
        (uid,),
    ).fetchall()
    items = [dict(r) for r in rows]
    if not query.strip():
        return items[:5]
    q_tokens = {t for t in _norm(query).split() if len(t) > 2}
    if not q_tokens:
        return items[:5]
    items.sort(key=lambda m: -sum(1 for t in q_tokens if t in _norm(m["content"])))
    return items[:5]


def execute_proposal(
    proposal_id: int,
    user_id: int,
    overrides: dict[str, Any] | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    ov = {k: v for k, v in (overrides or {}).items() if v is not None}

    with get_db(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM assistant_proposals WHERE id = ? AND user_id = ?",
            (proposal_id, user_id),
        ).fetchone()
        if not row:
            raise ValueError("Proposta não encontrada.")
        if row["status"] != "pending":
            raise ValueError("Esta proposta já foi resolvida anteriormente.")

        prop = _row_to_proposal(row)
        payload = {**prop["payload"], **ov}
        action_type = prop["action_type"]
        created_item: dict[str, Any] | None = None

        if action_type == "create_transaction":
            is_est = bool(payload.get("is_estimated", False))
            amt = float(payload.get("amount") or 0.0)
            if amt <= 0:
                amt = 300.0 if is_est else 1.0
            tx_scope = payload.get("scope") if payload.get("scope") in {"personal", "couple"} else prop["scope"]
            tx_date = str(payload.get("date") or dt.date.today().isoformat())[:10]
            due_val = str(payload.get("due_date"))[:10] if payload.get("due_date") else tx_date
            tx_status = "pending" if is_est else str(payload.get("status") or "pending")
            if tx_status not in {"paid", "pending"}:
                tx_status = "pending"

            cur = conn.execute(
                """
                INSERT INTO transactions
                    (user_id, scope, type, amount, description, category, date, due_date,
                     status, source, external_id, notes, is_estimated, estimated_min,
                     estimated_max, needs_update_reason, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'assistant_proposal', NULL, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    tx_scope,
                    payload.get("type", "expense"),
                    round(amt, 2),
                    str(payload.get("description") or prop["title"])[:160],
                    str(payload.get("category") or "Outros")[:60],
                    tx_date,
                    due_val,
                    tx_status,
                    str(payload.get("notes") or "")[:300],
                    1 if is_est else 0,
                    round(float(payload["estimated_min"]), 2) if payload.get("estimated_min") is not None else None,
                    round(float(payload["estimated_max"]), 2) if payload.get("estimated_max") is not None else None,
                    str(payload.get("needs_update_reason") or "")[:240],
                    now,
                ),
            )
            tx_id = cur.lastrowid
            created_row = conn.execute(
                """
                SELECT t.*, COALESCE(u.nickname, 'Adriel') AS author_name
                FROM transactions t LEFT JOIN users u ON u.id = t.user_id
                WHERE t.id = ?
                """,
                (tx_id,),
            ).fetchone()
            created_item = dict(created_row)
            if is_est:
                conn.execute(
                    """
                    UPDATE assistant_memories
                    SET related_tx_id = ?, updated_at = ?
                    WHERE user_id = ? AND related_tx_id IS NULL AND status = 'active'
                      AND content LIKE ?
                    """,
                    (tx_id, now, user_id, f"%{str(payload.get('description', ''))[:20]}%"),
                )

        elif action_type == "resolve_estimate":
            tx_id = int(payload["tx_id"])
            amt = float(payload.get("amount") or 0.0)
            if amt <= 0:
                raise ValueError("Informe um valor real maior que zero.")
            existing_tx = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
            if not existing_tx:
                raise ValueError("Débito original não encontrado para atualização.")
            mark_paid = bool(payload.get("mark_paid", False))
            new_status = "paid" if mark_paid else str(existing_tx["status"])
            new_notes = str(payload.get("notes") or existing_tx["notes"] or "")[:300]

            conn.execute(
                """
                UPDATE transactions
                SET amount = ?,
                    is_estimated = 0,
                    estimated_min = NULL,
                    estimated_max = NULL,
                    needs_update_reason = '',
                    status = ?,
                    notes = ?
                WHERE id = ?
                """,
                (round(amt, 2), new_status, new_notes, tx_id),
            )
            conn.execute(
                """
                UPDATE assistant_memories
                SET status = 'resolved', updated_at = ?
                WHERE related_tx_id = ? AND status = 'active'
                """,
                (now, tx_id),
            )
            created_row = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
            created_item = dict(created_row)

        elif action_type == "create_task":
            t_scope = payload.get("scope") if payload.get("scope") in {"personal", "couple"} else prop["scope"]
            cur = conn.execute(
                """
                INSERT INTO tasks
                    (user_id, scope, title, description, due_date, priority, category, status, source, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'todo', 'assistant_proposal', ?)
                """,
                (
                    user_id,
                    t_scope,
                    str(payload.get("title") or prop["title"])[:180],
                    str(payload.get("description") or "")[:300],
                    payload.get("due_date") or dt.date.today().isoformat(),
                    payload.get("priority") or "alta",
                    payload.get("category") or "financeiro",
                    now,
                ),
            )
            created_row = conn.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
            created_item = dict(created_row)

        elif action_type == "contribute_goal":
            goal_id = int(payload["goal_id"])
            amt = round(float(payload.get("amount") or 0.0), 2)
            if amt <= 0:
                raise ValueError("Informe um valor de aporte maior que zero.")
            goal = conn.execute("SELECT * FROM goals WHERE id = ?", (goal_id,)).fetchone()
            if not goal:
                raise ValueError("Objetivo/sonho não encontrado para aporte.")
            today_iso = dt.date.today().isoformat()
            conn.execute(
                """
                UPDATE goals
                SET current_amount = ROUND(current_amount + ?, 2), updated_at = ?
                WHERE id = ?
                """,
                (amt, now, goal_id),
            )
            conn.execute(
                """
                INSERT INTO goal_contributions (goal_id, user_id, amount, note, date, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (goal_id, user_id, amt, str(payload.get("note") or "Aporte por voz")[:180], today_iso, now),
            )
            created_row = conn.execute("SELECT * FROM goals WHERE id = ?", (goal_id,)).fetchone()
            created_item = dict(created_row)

        conn.execute(
            """
            UPDATE assistant_proposals
            SET status = 'approved', payload_json = ?, result_json = ?, resolved_at = ?
            WHERE id = ?
            """,
            (
                json.dumps(payload, ensure_ascii=False),
                json.dumps(created_item or {}, ensure_ascii=False),
                now,
                proposal_id,
            ),
        )
        updated = conn.execute("SELECT * FROM assistant_proposals WHERE id = ?", (proposal_id,)).fetchone()

    return {"ok": True, "proposal": _row_to_proposal(updated), "item": created_item}


def reject_proposal(
    proposal_id: int,
    user_id: int,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_db(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM assistant_proposals WHERE id = ? AND user_id = ?",
            (proposal_id, user_id),
        ).fetchone()
        if not row:
            raise ValueError("Proposta não encontrada.")
        conn.execute(
            "UPDATE assistant_proposals SET status = 'rejected', resolved_at = ? WHERE id = ?",
            (now, proposal_id),
        )
        updated = conn.execute("SELECT * FROM assistant_proposals WHERE id = ?", (proposal_id,)).fetchone()
    return {"ok": True, "proposal": _row_to_proposal(updated)}


def finalize_interaction_background(
    db_path: str | Path | None,
    uid: int,
    write_scope: str,
    user_msg_id: int | None,
    assistant_msg_id: int | None,
    user_text: str,
    reply_text: str,
) -> None:
    """Executa pós-processamento pesado (persona, FTS5 e resumo rolante) fora da latência de resposta."""
    try:
        with get_db(db_path) as conn:
            evolve_user_persona(conn, uid, user_text, write_scope)
            if user_msg_id:
                index_chat_message_fts(conn, int(user_msg_id), uid, user_text)
            if assistant_msg_id:
                index_chat_message_fts(conn, int(assistant_msg_id), uid, reply_text)
            maybe_roll_conversation_summary(conn, uid, write_scope)
    except Exception:
        pass


class ReActOrchestrator:
    """Orquestrador ReAct single-pass: executa ferramentas Python e sintetiza com streaming/tiering."""

    def _choose_llm_tier(
        self,
        settings_fast_rules: bool,
        norm_text: str,
        has_proposals: bool,
        is_voice: bool = False,
    ) -> tuple[str, int]:
        planning_words = (
            "planej",
            "estrateg",
            "compar",
            "detalh",
            "passo a passo",
            "explica",
            "invest",
            "renegoci",
            "quitar tudo",
            "proximos meses",
        )
        ultra_simple_checks = (
            "qual meu saldo",
            "qual e meu saldo",
            "meu saldo",
            "saldo atual",
            "o que esta estimado",
            "o que falta atualizar",
            "status financeiro",
        )
        if (
            settings_fast_rules
            and not has_proposals
            and len(norm_text) <= 48
            and any(norm_text == p or norm_text.startswith(p) for p in ultra_simple_checks)
            and not any(pw in norm_text for pw in planning_words)
        ):
            return "deterministic", 0

        if len(norm_text) >= 140 or any(pw in norm_text for pw in planning_words):
            return "deep", 360

        return "fast", (220 if is_voice else 260)

    def _build_compact_context(
        self,
        nickname: str,
        eff_scope: str,
        intent_label: str,
        aval: dict[str, Any] | None,
        alerts: list[dict[str, Any]],
        proposals: list[dict[str, Any]],
        tool_observations: list[str],
    ) -> str:
        """Gera contexto tabular compacto (~150-220 tokens) em vez de JSON bruto."""
        scope_lbl = "Casal" if eff_scope == "couple" else ("Todos" if eff_scope == "all" else "Pessoal")
        lines = [f"Usuario={nickname} | Modo={scope_lbl} | Intencao={intent_label}"]
        if aval:
            lines.append(
                f"Aval={aval['verdict'].upper()} | Saldo=R$ {aval['current_balance']:.2f} | "
                f"Previsto=R$ {aval['projected_after_extra']:.2f} | Score={aval['score']}/100 | "
                f"Estimados={aval['estimated_count']} (R$ {aval['estimated_total']:.2f}) | "
                f"Atrasos={aval['overdue_count']}"
            )
        if alerts:
            short_alerts = " ; ".join(f"{a['title']}: {str(a.get('detail', ''))[:80]}" for a in alerts[:4])
            lines.append(f"Alertas=[{short_alerts}]")
        if proposals:
            short_props = " ; ".join(f"{p['title']} ({p['summary'][:70]})" for p in proposals[:3])
            lines.append(f"Propostas_Pendentes=[{short_props}]")
        if tool_observations:
            obs_text = " ".join(tool_observations)[:450]
            lines.append(f"Dados_Python={obs_text}")
        return "\n".join(lines)

    def _match_estimated_item(self, norm_text: str, estimated_items: list[dict[str, Any]]) -> dict[str, Any] | None:
        if not estimated_items:
            return None
        if len(estimated_items) == 1:
            return estimated_items[0]
        tokens = {w for w in norm_text.split() if len(w) > 3}
        best: dict[str, Any] | None = None
        best_score = 0
        for item in estimated_items:
            hay = _norm(f"{item['description']} {item['category']} {item.get('needs_update_reason', '')}")
            score = sum(1 for t in tokens if t in hay)
            if score > best_score:
                best_score = score
                best = item
        return best or estimated_items[0]

    def _try_bounded_react_json(self, raw: str) -> dict[str, Any] | None:
        cleaned = (raw or "").strip()
        if not cleaned:
            return None
        m = re.search(r"\{.*\}", cleaned, flags=re.S)
        if not m:
            return None
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else None
        except json.JSONDecodeError:
            return None

    def _prepare_turn(
        self,
        text: str,
        user: dict[str, Any],
        scope: str = "personal",
        db_path: str | Path | None = None,
        is_voice: bool = False,
    ) -> dict[str, Any]:
        uid = int(user["id"])
        nickname = str(user.get("nickname") or user.get("full_name") or "você")
        read_scope = scope if scope in {"personal", "couple", "all"} else "personal"
        write_scope = "couple" if scope == "couple" else "personal"
        eff_scope = read_scope
        norm_text = _norm(text)
        now_iso = utc_now_iso()
        today_iso = dt.date.today().isoformat()
        settings = get_settings(db_path)

        thought_steps: list[dict[str, str]] = []
        proposals: list[dict[str, Any]] = []
        alerts: list[dict[str, Any]] = []
        aval: dict[str, Any] | None = None
        tool_observations: list[str] = []

        is_uncertainty = any(
            k in norm_text
            for k in ("nao sei", "sem valor", "estim", "uns ", "mais ou menos", "por volta", "aprox")
        )
        is_debt_event = any(
            k in norm_text
            for k in (
                "apreendid",
                "apreensao",
                "guincho",
                "patio",
                "tenho mais um debito",
                "mais um debito",
                "outro debito",
                "novo debito",
                "debito pra pagar",
                "debito para pagar",
                "divida",
                "tenho que pagar",
                "vou ter que pagar",
                "multa",
                "conserto",
            )
        )
        is_update_estimate = any(
            k in norm_text
            for k in ("atualiz", "valor real", "ficou em", "ficou ", "saiu por", "descobri o valor", "ja sei o valor")
        )
        is_aval_request = any(
            k in norm_text
            for k in (
                "aval",
                "posso gastar",
                "posso comprar",
                "consigo pagar",
                "como estou",
                "como estao",
                "minhas financas",
                "saude financeira",
                "o que falta atualizar",
                "pendencia",
                "estimad",
                "resumo financeiro",
                "planejamento",
            )
        )

        extracted_amt = _extract_first_amount(norm_text)

        with get_db(db_path) as conn:
            estimated_items = tool_list_estimated_debts(conn, uid, eff_scope)

            if is_update_estimate and estimated_items and extracted_amt:
                target = self._match_estimated_item(norm_text, estimated_items)
                if target:
                    mark_paid = any(k in norm_text for k in ("paguei", "ja paguei", "quitad", "pago"))
                    prop = tool_propose_update_estimate(
                        conn,
                        uid,
                        write_scope,
                        target,
                        new_amount=extracted_amt,
                        mark_paid=mark_paid,
                        notes=f"Atualizado via conversa: {text[:120]}",
                    )
                    proposals.append(prop)
                    thought_steps.append(
                        {
                            "tool": "list_estimated_debts",
                            "label": "Consultar débitos em amarelo",
                            "observation": f"Encontrado '{target['description']}' (estimado em R$ {float(target['amount']):.2f}).",
                        }
                    )
                    thought_steps.append(
                        {
                            "tool": "propose_update_estimate",
                            "label": "Propor atualização do valor real",
                            "observation": f"Proposta #{prop['id']} criada para atualizar para R$ {extracted_amt:.2f} aguardando sua confirmação.",
                        }
                    )
                    aval = tool_simulate_financial_aval(conn, uid, eff_scope, extra_expense=0.0)
                    tool_observations.append(
                        f"Proposta de atualização para '{target['description']}': de R$ {float(target['amount']):.2f} para R$ {extracted_amt:.2f}."
                    )

            elif is_debt_event or (is_uncertainty and any(k in norm_text for k in ("debito", "gasto", "conta", "pagar", "moto", "carro"))):
                est_meta = _estimate_debt_scenario(norm_text, text)
                has_exact = extracted_amt is not None and not is_uncertainty
                eff_amount = extracted_amt if extracted_amt is not None else est_meta["amount"]
                is_est_flag = not has_exact

                aval = tool_simulate_financial_aval(conn, uid, eff_scope, extra_expense=eff_amount)
                thought_steps.append(
                    {
                        "tool": "simulate_financial_aval",
                        "label": "Analisar impacto no saldo e orçamento",
                        "observation": (
                            f"Saldo R$ {aval['current_balance']:.2f}; com +R$ {eff_amount:.2f}, "
                            f"previsto R$ {aval['projected_after_extra']:.2f} ({aval['verdict'].upper()})."
                        ),
                    }
                )

                tx_payload = {
                    "type": "expense",
                    "amount": eff_amount,
                    "description": est_meta["description"],
                    "category": est_meta["category"],
                    "date": today_iso,
                    "due_date": today_iso,
                    "status": "pending",
                    "notes": f"Relatado na conversa: {text[:180]}",
                    "is_estimated": is_est_flag,
                    "estimated_min": est_meta["estimated_min"] if is_est_flag else None,
                    "estimated_max": est_meta["estimated_max"] if is_est_flag else None,
                    "needs_update_reason": est_meta["reason"] if is_est_flag else "",
                }
                prop_title = (
                    f"{'Registrar débito estimado (amarelo)' if is_est_flag else 'Registrar débito pendente'}: "
                    f"{est_meta['description']}"
                )
                prop_summary = (
                    f"Valor {'estimado em' if is_est_flag else 'informado de'} R$ {eff_amount:.2f}"
                    + (
                        f" (faixa R$ {est_meta['estimated_min']:.0f}–R$ {est_meta['estimated_max']:.0f}). Você pode editar o valor antes de confirmar."
                        if is_est_flag
                        else ". Você pode marcar como estimado ou ajustar o valor antes de confirmar."
                    )
                )
                tx_prop = tool_propose_create_transaction(
                    conn, uid, write_scope, tx_payload, title=prop_title, summary=prop_summary
                )
                proposals.append(tx_prop)
                thought_steps.append(
                    {
                        "tool": "propose_create_transaction",
                        "label": "Preparar lançamento com aprovação humana",
                        "observation": f"Proposta #{tx_prop['id']} pronta para você confirmar ({'amarelo estimado' if is_est_flag else 'valor exato'}).",
                    }
                )

                if is_est_flag:
                    task_prop = tool_propose_create_task(
                        conn,
                        uid,
                        write_scope,
                        title=est_meta["task_title"],
                        due_date=today_iso,
                        priority="alta",
                        description=est_meta["reason"],
                    )
                    proposals.append(task_prop)
                    tool_save_memory(
                        conn,
                        uid,
                        write_scope,
                        topic="debito_estimado",
                        content=f"{est_meta['description']} (estimado em R$ {eff_amount:.2f}) — aguarda valor real.",
                        importance="alta",
                    )
                    alerts.append(
                        {
                            "level": "warning",
                            "tx_id": None,
                            "title": "Ficará em amarelo até confirmar o valor real",
                            "detail": f"Estimativa sugerida: R$ {eff_amount:.2f} (faixa R$ {est_meta['estimated_min']:.0f}–R$ {est_meta['estimated_max']:.0f}).",
                        }
                    )
                tool_observations.append(
                    f"Saldo R$ {aval['current_balance']:.2f}, impacto previsto R$ {aval['projected_after_extra']:.2f}. Proposta aguardando aprovação."
                )

            elif is_aval_request:
                extra_val = extracted_amt if any(k in norm_text for k in ("gastar", "comprar", "pagar")) and extracted_amt else 0.0
                aval = tool_simulate_financial_aval(conn, uid, eff_scope, extra_expense=extra_val)
                alerts.extend(aval["warnings"])
                charts = build_charts_payload(conn, uid, scope=eff_scope)
                memories = tool_search_memories(conn, uid, text)
                goals_agenda = build_agenda_snapshot(db_path, user_id=uid, scope=eff_scope)

                thought_steps.append(
                    {
                        "tool": "simulate_financial_aval",
                        "label": "Calcular Aval Financeiro",
                        "observation": (
                            f"Veredicto {aval['verdict'].upper()} | Saldo R$ {aval['current_balance']:.2f} | "
                            f"Previsto R$ {aval['projected_balance']:.2f} | Estimados: {aval['estimated_count']}."
                        ),
                    }
                )
                thought_steps.append(
                    {
                        "tool": "analyze_categories_and_trends",
                        "label": "Analisar categorias e orçamento",
                        "observation": f"{len(charts['category_breakdown'])} categoria(s), Score {aval['score']}/100.",
                    }
                )
                if memories:
                    thought_steps.append(
                        {
                            "tool": "search_memories",
                            "label": "Consultar memória financeira",
                            "observation": f"{len(memories)} ponto(s): {memories[0]['content'][:80]}",
                        }
                    )
                tool_observations.append(
                    f"Aval {aval['verdict'].upper()}: saldo R$ {aval['current_balance']:.2f}, previsto R$ {aval['projected_balance']:.2f}, "
                    f"{aval['estimated_count']} estimado(s) R$ {aval['estimated_total']:.2f}, {len(goals_agenda['today_tasks'])} tarefa(s) hoje."
                )

            else:
                # Execução ReAct single-pass determinística em Python (~2 ms, sem chamadas extras ao LLM)
                extra_val = (
                    extracted_amt
                    if extracted_amt and any(k in norm_text for k in ("gastar", "comprar", "pagar", "parcela", "investir", "custa"))
                    else 0.0
                )
                aval = tool_simulate_financial_aval(conn, uid, eff_scope, extra_expense=extra_val)
                alerts.extend(aval["warnings"])
                charts = build_charts_payload(conn, uid, scope=eff_scope)
                memories = tool_search_memories(conn, uid, text)
                agenda = build_agenda_snapshot(db_path, user_id=uid, scope=eff_scope)
                goals = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT title, target_amount, current_amount, scope FROM goals WHERE status = 'active' ORDER BY id DESC LIMIT 4"
                    ).fetchall()
                ]

                thought_steps.append(
                    {
                        "tool": "get_financial_overview",
                        "label": "Consultar finanças e alertas",
                        "observation": (
                            f"Saldo R$ {aval['current_balance']:.2f}, Previsto R$ {aval['projected_after_extra']:.2f}, "
                            f"Estimados: {aval['estimated_count']}."
                        ),
                    }
                )
                if charts["category_breakdown"]:
                    top = ", ".join(f"{c['category']}: R$ {c['spent']:.2f}" for c in charts["category_breakdown"][:3])
                    cat_obs = f"Top categorias: {top}."
                    thought_steps.append({"tool": "analyze_categories_and_trends", "label": "Analisar categorias", "observation": cat_obs})
                    tool_observations.append(cat_obs)
                if goals or agenda["today_tasks"]:
                    ga_obs = (
                        f"Metas ({len(goals)}): {', '.join(g['title'] for g in goals[:3]) or 'nenhuma'}; "
                        f"Tarefas hoje: {len(agenda['today_tasks'])}."
                    )
                    thought_steps.append({"tool": "get_goals_and_agenda", "label": "Consultar metas e agenda", "observation": ga_obs})
                    tool_observations.append(ga_obs)
                if memories:
                    tool_observations.append(f"Memórias: {', '.join(m['content'][:60] for m in memories[:2])}.")

            # Deduplica alertas por título
            dedup_alerts: list[dict[str, Any]] = []
            seen_titles: set[str] = set()
            for a in alerts:
                if a["title"] not in seen_titles:
                    seen_titles.add(a["title"])
                    dedup_alerts.append(a)
            alerts = dedup_alerts

            adaptive_system_prompt = build_adaptive_system_prompt(
                conn,
                user,
                scope=eff_scope,
                agent_role="copilot",
                query=text,
            )

        intent_label = (
            "update_estimate"
            if is_update_estimate
            else (
                "debt_event"
                if is_debt_event
                else ("aval_request" if is_aval_request else "open_query")
            )
        )
        privacy_route = (
            "private"
            if any(k in norm_text for k in PRIVATE_CHAT_KEYWORDS)
            or is_debt_event
            or is_aval_request
            or is_update_estimate
            or bool(proposals)
            else "general"
        )
        tier, max_tokens = self._choose_llm_tier(
            settings.fast_deterministic_replies,
            norm_text,
            has_proposals=bool(proposals),
            is_voice=is_voice,
        )
        compact_context = self._build_compact_context(
            nickname=nickname,
            eff_scope=eff_scope,
            intent_label=intent_label,
            aval=aval,
            alerts=alerts,
            proposals=proposals,
            tool_observations=tool_observations,
        )
        return {
            "uid": uid,
            "nickname": nickname,
            "eff_scope": eff_scope,
            "write_scope": write_scope,
            "now_iso": now_iso,
            "thought_steps": thought_steps,
            "proposals": proposals,
            "alerts": alerts,
            "aval": aval,
            "intent_label": intent_label,
            "privacy_route": privacy_route,
            "tier": tier,
            "max_tokens": max_tokens,
            "adaptive_system_prompt": adaptive_system_prompt,
            "compact_context": compact_context,
        }

    def _persist_and_schedule_postprocess(
        self,
        db_path: str | Path | None,
        prepared: dict[str, Any],
        user_text: str,
        reply: str,
        provider: str,
        latency_ms: int,
        background_tasks: Any = None,
    ) -> None:
        meta_json = json.dumps(
            {
                "thought_steps": [s.get("tool") for s in prepared["thought_steps"]],
                "alerts_count": len(prepared["alerts"]),
                "proposals_count": len(prepared["proposals"]),
                "model_tier": prepared["tier"],
            },
            ensure_ascii=False,
        )
        with get_db(db_path) as conn:
            u_cur = conn.execute(
                """
                INSERT INTO chat_messages
                    (user_id, scope, role, content, ai_provider, metadata_json, intent, privacy_route, latency_ms, created_at)
                VALUES (?, ?, 'user', ?, 'react', '{}', ?, ?, ?, ?)
                """,
                (
                    prepared["uid"],
                    prepared["eff_scope"],
                    user_text,
                    prepared["intent_label"],
                    prepared["privacy_route"],
                    latency_ms,
                    prepared["now_iso"],
                ),
            )
            a_cur = conn.execute(
                """
                INSERT INTO chat_messages
                    (user_id, scope, role, content, ai_provider, metadata_json, intent, privacy_route, latency_ms, created_at)
                VALUES (?, ?, 'assistant', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    prepared["uid"],
                    prepared["eff_scope"],
                    reply,
                    provider,
                    meta_json,
                    prepared["intent_label"],
                    prepared["privacy_route"],
                    latency_ms,
                    prepared["now_iso"],
                ),
            )
            user_msg_id = int(u_cur.lastrowid) if u_cur.lastrowid else None
            assistant_msg_id = int(a_cur.lastrowid) if a_cur.lastrowid else None

        if background_tasks is not None and hasattr(background_tasks, "add_task"):
            background_tasks.add_task(
                finalize_interaction_background,
                db_path,
                prepared["uid"],
                prepared["write_scope"],
                user_msg_id,
                assistant_msg_id,
                user_text,
                reply,
            )
        else:
            finalize_interaction_background(
                db_path,
                prepared["uid"],
                prepared["write_scope"],
                user_msg_id,
                assistant_msg_id,
                user_text,
                reply,
            )

    async def run(
        self,
        text: str,
        user: dict[str, Any],
        scope: str = "personal",
        db_path: str | Path | None = None,
        ai_router: HybridAIRouter | None = None,
        background_tasks: Any = None,
        is_voice: bool = False,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        prepared = self._prepare_turn(
            text=text,
            user=user,
            scope=scope,
            db_path=db_path,
            is_voice=is_voice,
        )

        if prepared["tier"] == "deterministic":
            provider = "fast-rules"
            reply = self._build_deterministic_reply(
                nickname=prepared["nickname"],
                eff_scope=prepared["eff_scope"],
                proposals=prepared["proposals"],
                alerts=prepared["alerts"],
                aval=prepared["aval"],
            )
        else:
            router = ai_router or HybridAIRouter(db_path)
            ai_res = await router.generate(
                prompt=f"{prepared['compact_context']}\n\nMensagem ({prepared['nickname']}): {text}",
                system_prompt=prepared["adaptive_system_prompt"],
                privacy=prepared["privacy_route"],
                max_tokens=prepared["max_tokens"],
                tier=prepared["tier"],
            )
            provider = ai_res["provider"]
            reply = ai_res["text"] or self._build_deterministic_reply(
                nickname=prepared["nickname"],
                eff_scope=prepared["eff_scope"],
                proposals=prepared["proposals"],
                alerts=prepared["alerts"],
                aval=prepared["aval"],
            )

        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        self._persist_and_schedule_postprocess(
            db_path=db_path,
            prepared=prepared,
            user_text=text,
            reply=reply,
            provider=provider,
            latency_ms=latency_ms,
            background_tasks=background_tasks,
        )

        return {
            "ok": True,
            "reply_text": reply,
            "speak_text": _clean_for_speech(reply),
            "ai_provider": provider,
            "privacy_route": prepared["privacy_route"],
            "model_tier": prepared["tier"],
            "latency_ms": latency_ms,
            "ttft_ms": latency_ms,
            "user_nickname": prepared["nickname"],
            "thought_steps": prepared["thought_steps"],
            "alerts": prepared["alerts"],
            "proposals": prepared["proposals"],
            "aval": prepared["aval"],
            "action": {"type": "react_copilot", "route": None, "params": {}, "executed": False},
        }

    async def stream_run(
        self,
        text: str,
        user: dict[str, Any],
        scope: str = "personal",
        db_path: str | Path | None = None,
        ai_router: HybridAIRouter | None = None,
        background_tasks: Any = None,
        is_voice: bool = False,
    ) -> AsyncIterator[dict[str, Any]]:
        t0 = time.perf_counter()
        prepared = self._prepare_turn(
            text=text,
            user=user,
            scope=scope,
            db_path=db_path,
            is_voice=is_voice,
        )

        yield {
            "type": "meta",
            "intent": prepared["intent_label"],
            "model_tier": prepared["tier"],
            "privacy_route": prepared["privacy_route"],
            "thought_steps": prepared["thought_steps"],
            "alerts": prepared["alerts"],
            "proposals": prepared["proposals"],
            "aval": prepared["aval"],
        }

        ttft_ms: int | None = None
        provider = "local-rules"
        chunks: list[str] = []

        if prepared["tier"] == "deterministic":
            provider = "fast-rules"
            det = self._build_deterministic_reply(
                nickname=prepared["nickname"],
                eff_scope=prepared["eff_scope"],
                proposals=prepared["proposals"],
                alerts=prepared["alerts"],
                aval=prepared["aval"],
            )
            ttft_ms = max(1, int((time.perf_counter() - t0) * 1000))
            chunks.append(det)
            yield {"type": "token", "text": det, "provider": provider}
        else:
            router = ai_router or HybridAIRouter(db_path)
            prompt_str = f"{prepared['compact_context']}\n\nMensagem ({prepared['nickname']}): {text}"
            async for evt in router.stream_generate(
                prompt=prompt_str,
                system_prompt=prepared["adaptive_system_prompt"],
                privacy=prepared["privacy_route"],
                max_tokens=prepared["max_tokens"],
                tier=prepared["tier"],
            ):
                piece = str(evt.get("text") or "")
                if not piece:
                    continue
                if ttft_ms is None:
                    ttft_ms = max(1, int((time.perf_counter() - t0) * 1000))
                provider = str(evt.get("provider") or provider)
                chunks.append(piece)
                yield {"type": "token", "text": piece, "provider": provider}

            if not chunks:
                provider = "local-rules"
                det = self._build_deterministic_reply(
                    nickname=prepared["nickname"],
                    eff_scope=prepared["eff_scope"],
                    proposals=prepared["proposals"],
                    alerts=prepared["alerts"],
                    aval=prepared["aval"],
                )
                ttft_ms = max(1, int((time.perf_counter() - t0) * 1000))
                chunks.append(det)
                yield {"type": "token", "text": det, "provider": provider}

        reply = "".join(chunks).strip()
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        self._persist_and_schedule_postprocess(
            db_path=db_path,
            prepared=prepared,
            user_text=text,
            reply=reply,
            provider=provider,
            latency_ms=latency_ms,
            background_tasks=background_tasks,
        )

        reply_obj = {
            "role": "assistant",
            "content": reply,
            "ai_provider": provider,
            "privacy_route": prepared["privacy_route"],
            "model_tier": prepared["tier"],
            "latency_ms": latency_ms,
            "ttft_ms": ttft_ms or latency_ms,
            "thought_steps": prepared["thought_steps"],
            "alerts": prepared["alerts"],
            "proposals": prepared["proposals"],
            "aval": prepared["aval"],
        }
        yield {
            "type": "done",
            "reply": reply_obj,
            "ai_provider": provider,
            "model_tier": prepared["tier"],
            "latency_ms": latency_ms,
            "ttft_ms": ttft_ms or latency_ms,
        }

    def _build_deterministic_reply(
        self,
        nickname: str,
        eff_scope: str,
        proposals: list[dict[str, Any]],
        alerts: list[dict[str, Any]],
        aval: dict[str, Any] | None,
    ) -> str:
        parts: list[str] = []
        scope_lbl = "do casal" if eff_scope == "couple" else "seu espaço pessoal"

        if proposals:
            first = proposals[0]
            parts.append(
                f"{nickname}, preparei a proposta '{first['title']}' ({first['summary']}) — "
                "ela não foi gravada sozinha: confira ou edite o valor no cartão abaixo e toque em Confirmar."
            )
            if len(proposals) > 1:
                parts.append(f"Também deixei pronta a sugestão de lembrete: '{proposals[1]['title']}'.")

        if aval:
            verdict_txt = {
                "verde": "VERDE (folga segura)",
                "amarelo": "AMARELO (atenção / estimativas ou vencimentos abertos)",
                "vermelho": "VERMELHO (aperto no saldo previsto)",
            }.get(aval["verdict"], aval["verdict"])
            prefix = "No aval financeiro" if parts else f"{nickname}, no aval financeiro"
            parts.append(
                f"{prefix} {scope_lbl}: status {verdict_txt}, saldo atual R$ {aval['current_balance']:.2f}, "
                f"saldo previsto R$ {aval['projected_after_extra']:.2f} e Score {aval['score']}/100."
            )
            if aval["estimated_count"] > 0:
                desc_list = ", ".join(it["description"] for it in aval["estimated_items"][:2])
                parts.append(
                    f"Alerta em amarelo: você tem {aval['estimated_count']} débito(s) estimado(s) "
                    f"totalizando R$ {aval['estimated_total']:.2f} ({desc_list}). "
                    "Já sabe o valor real de algum deles para atualizarmos agora?"
                )
            elif aval["suggestions"]:
                parts.append(aval["suggestions"][0])

        if not parts:
            parts.append(f"Oi, {nickname}! Analisei seu painel {scope_lbl} e está tudo pronto para você acompanhar.")

        return " ".join(parts)
