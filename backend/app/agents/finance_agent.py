"""Agente de Saúde Financeira: fluxo mensal, orçamentos, alertas e Score 0–100."""

from __future__ import annotations

import datetime as dt
import sqlite3
from pathlib import Path
from typing import Any

from ..ai.router import HybridAIRouter
from ..db import get_db
from .base import BaseAgent


def compute_financial_health(
    conn: sqlite3.Connection,
    year_month: str | None = None,
) -> dict[str, Any]:
    today = dt.date.today()
    month = year_month or today.strftime("%Y-%m")
    today_iso = today.isoformat()
    next_7_iso = (today + dt.timedelta(days=7)).isoformat()
    next_30_iso = (today + dt.timedelta(days=30)).isoformat()

    month_like = f"{month}-%"
    paid_rows = conn.execute(
        """
        SELECT type, category, amount
        FROM transactions
        WHERE status = 'paid' AND date LIKE ?
        """,
        (month_like,),
    ).fetchall()

    income_paid = 0.0
    expense_paid = 0.0
    spent_by_category: dict[str, float] = {}

    for row in paid_rows:
        amt = float(row["amount"] or 0.0)
        if row["type"] == "income":
            income_paid += amt
        else:
            expense_paid += amt
            cat = str(row["category"] or "Outros")
            spent_by_category[cat] = spent_by_category.get(cat, 0.0) + amt

    balance = round(income_paid - expense_paid, 2)
    savings_rate = (
        round(((income_paid - expense_paid) / income_paid) * 100.0, 1)
        if income_paid > 0
        else 0.0
    )

    pending_rows = conn.execute(
        """
        SELECT id, type, amount, description, category, date, COALESCE(due_date, date) AS effective_due
        FROM transactions
        WHERE status = 'pending' AND type = 'expense'
        ORDER BY effective_due ASC
        """
    ).fetchall()

    overdue_bills: list[dict[str, Any]] = []
    upcoming_7d_bills: list[dict[str, Any]] = []
    upcoming_30d_total = 0.0

    for row in pending_rows:
        due = str(row["effective_due"] or today_iso)
        amt = float(row["amount"] or 0.0)
        item = {
            "id": row["id"],
            "description": row["description"],
            "amount": round(amt, 2),
            "due_date": due,
            "category": row["category"],
        }
        if due < today_iso:
            overdue_bills.append(item)
        elif due <= next_7_iso:
            upcoming_7d_bills.append(item)
        if due <= next_30_iso:
            upcoming_30d_total += amt

    budget_rows = conn.execute(
        "SELECT category, monthly_limit FROM budgets ORDER BY category ASC"
    ).fetchall()
    budgets_map = {str(r["category"]): float(r["monthly_limit"]) for r in budget_rows}

    all_cats = sorted(set(budgets_map.keys()) | set(spent_by_category.keys()))
    categories_report: list[dict[str, Any]] = []
    over_budget_count = 0

    for cat in all_cats:
        spent = round(spent_by_category.get(cat, 0.0), 2)
        limit_val = round(budgets_map.get(cat, 0.0), 2)
        pct = round((spent / limit_val) * 100.0, 1) if limit_val > 0 else 0.0
        over = limit_val > 0 and spent > limit_val
        if over:
            over_budget_count += 1
        categories_report.append(
            {
                "category": cat,
                "spent": spent,
                "limit": limit_val,
                "percent": pct,
                "over_budget": over,
            }
        )

    categories_report.sort(key=lambda c: (-c["spent"], c["category"]))

    # Cálculo determinístico do Score de Saúde Financeira (0 a 100)
    score = 65
    factors: list[str] = []

    if income_paid > 0:
        if savings_rate >= 20:
            score += 20
            factors.append(f"Ótima taxa de poupança ({savings_rate:.1f}%)")
        elif savings_rate >= 10:
            score += 12
            factors.append(f"Poupança positiva ({savings_rate:.1f}%)")
        elif savings_rate >= 0:
            score += 4
            factors.append(f"Mês no azul, margem apertada ({savings_rate:.1f}%)")
        else:
            score -= 20
            factors.append(f"Gastos acima da receita ({savings_rate:.1f}%)")
    elif expense_paid > 0:
        score -= 10
        factors.append("Despesas lançadas sem receitas registradas no mês")
    else:
        factors.append("Sem movimentações pagas no mês atual")

    if len(overdue_bills) == 0:
        score += 8
        factors.append("Nenhuma conta em atraso")
    elif len(overdue_bills) == 1:
        score -= 15
        factors.append("1 conta em atraso")
    else:
        score -= 25
        factors.append(f"{len(overdue_bills)} contas em atraso")

    if over_budget_count == 0 and budgets_map:
        score += 7
        factors.append("Todos os orçamentos dentro do limite")
    elif over_budget_count > 0:
        penalty = min(24, over_budget_count * 8)
        score -= penalty
        factors.append(f"{over_budget_count} categoria(s) acima do orçamento")

    score = max(0, min(100, score))
    if score >= 80:
        health_label = "Excelente"
    elif score >= 60:
        health_label = "Saudável"
    elif score >= 40:
        health_label = "Atenção"
    else:
        health_label = "Crítico"

    return {
        "month": month,
        "income_paid": round(income_paid, 2),
        "expense_paid": round(expense_paid, 2),
        "balance": balance,
        "savings_rate": savings_rate,
        "overdue_count": len(overdue_bills),
        "overdue_total": round(sum(b["amount"] for b in overdue_bills), 2),
        "overdue_bills": overdue_bills,
        "due_7d_count": len(upcoming_7d_bills),
        "due_7d_total": round(sum(b["amount"] for b in upcoming_7d_bills), 2),
        "upcoming_7d_bills": upcoming_7d_bills,
        "due_30d_total": round(upcoming_30d_total, 2),
        "categories": categories_report,
        "score": score,
        "health_label": health_label,
        "factors": factors,
    }


class FinanceAgent(BaseAgent):
    name = "finance"
    display_name = "Agente Financeiro"
    description = "Calcula saúde financeira, monitora orçamentos e alerta vencimentos."
    privacy = "private"

    async def run(
        self,
        db_path: str | Path | None,
        ai_router: HybridAIRouter,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ctx = context or {}
        with get_db(db_path) as conn:
            report = compute_financial_health(conn, ctx.get("month"))

        ai_provider = "local-rules"
        advice = ""
        if not ctx.get("skip_ai"):
            top_cats = ", ".join(
                f"{c['category']}: R$ {c['spent']:.2f}" for c in report["categories"][:4] if c["spent"] > 0
            )
            prompt = (
                f"Mês {report['month']}: Receitas R$ {report['income_paid']:.2f}, "
                f"Despesas R$ {report['expense_paid']:.2f}, Saldo R$ {report['balance']:.2f}, "
                f"Score {report['score']}/100 ({report['health_label']}), "
                f"Atrasadas: {report['overdue_count']}, Vencendo em 7d: {report['due_7d_count']}. "
                f"Principais gastos: {top_cats or 'nenhum'}.\n"
                "Dê uma recomendação prática e curta em até 2 frases em PT-BR."
            )
            ai_res = await ai_router.generate(
                prompt=prompt,
                system_prompt="Você é um consultor financeiro pessoal direto e prático.",
                privacy="private",
                max_tokens=160,
            )
            ai_provider = ai_res["provider"]
            if ai_res["text"]:
                advice = ai_res["text"]

        summary = (
            f"Score {report['score']}/100 ({report['health_label']}) | "
            f"Saldo: R$ {report['balance']:.2f} | "
            f"Atrasadas: {report['overdue_count']} | Vencendo 7d: {report['due_7d_count']}."
        )
        if advice:
            summary = f"{summary}\n{advice}"

        return {
            "status": "ok",
            "ai_provider": ai_provider,
            "items_processed": len(report["categories"]) + report["overdue_count"] + report["due_7d_count"],
            "summary": summary,
            "details": report,
        }
