"""Motor analítico para dashboards diário, semanal e mensal + filtros Casal/Individual."""

from __future__ import annotations

import calendar
import datetime as dt
import sqlite3
from typing import Any

from ..agents.finance_agent import compute_financial_health

WEEKDAY_SHORT_PT = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
MONTH_SHORT_PT = ("", "Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez")


def transaction_scope_clause(
    user_id: int | None,
    scope: str = "all",
    alias: str = "",
) -> tuple[str, list[Any]]:
    p = f"{alias}." if alias else ""
    s = (scope or "all").lower().strip()
    if s == "personal" and user_id is not None:
        return f"{p}user_id = ? AND {p}scope = 'personal'", [user_id]
    if s == "couple":
        return (
            f"({p}scope = 'couple' OR {p}user_id IN "
            "(SELECT id FROM users WHERE share_finance_with_partner = 1))"
        ), []
    if user_id is not None and s == "mine":
        return f"{p}user_id = ?", [user_id]
    return "1=1", []


def agenda_scope_clause(
    user_id: int | None,
    scope: str = "all",
    alias: str = "",
) -> tuple[str, list[Any]]:
    p = f"{alias}." if alias else ""
    s = (scope or "all").lower().strip()
    if s == "personal" and user_id is not None:
        return f"{p}user_id = ? AND {p}scope = 'personal'", [user_id]
    if s == "couple":
        return f"{p}scope = 'couple'", []
    return "1=1", []


def _parse_ref_date(raw: str | None) -> dt.date:
    if raw:
        try:
            return dt.date.fromisoformat(raw.strip()[:10])
        except ValueError:
            pass
    return dt.date.today()


def _goal_enriched(row: sqlite3.Row, today: dt.date) -> dict[str, Any]:
    g = dict(row)
    target = float(g.get("target_amount") or 0.0)
    current = float(g.get("current_amount") or 0.0)
    remaining = max(0.0, round(target - current, 2))
    pct = round(min(100.0, (current / target) * 100.0), 1) if target > 0 else 0.0

    suggested_monthly = 0.0
    if remaining > 0 and g.get("target_date"):
        try:
            t_date = dt.date.fromisoformat(str(g["target_date"])[:10])
            months_left = max(1, ((t_date.year - today.year) * 12 + (t_date.month - today.month)))
            suggested_monthly = round(remaining / months_left, 2)
        except ValueError:
            pass

    g["remaining_amount"] = remaining
    g["progress_pct"] = pct
    g["suggested_monthly_saving"] = suggested_monthly
    return g


def build_period_dashboard(
    conn: sqlite3.Connection,
    user_id: int,
    scope: str = "personal",
    period: str = "daily",
    ref_date_str: str | None = None,
) -> dict[str, Any]:
    ref_date = _parse_ref_date(ref_date_str)
    period = (period or "daily").lower().strip()
    if period not in {"daily", "weekly", "monthly"}:
        period = "daily"
    scope = (scope or "personal").lower().strip()
    if scope not in {"personal", "couple", "all"}:
        scope = "personal"

    tx_where, tx_params = transaction_scope_clause(user_id, scope, alias="t")
    ag_where, ag_params = agenda_scope_clause(user_id, scope)

    if period == "daily":
        iso = ref_date.isoformat()
        txs = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT t.*, COALESCE(u.nickname, 'Adriel') AS author_name
                FROM transactions t
                LEFT JOIN users u ON u.id = t.user_id
                WHERE ({tx_where}) AND t.date = ?
                ORDER BY t.id DESC
                """,
                [*tx_params, iso],
            ).fetchall()
        ]
        income = round(sum(t["amount"] for t in txs if t["type"] == "income" and t["status"] == "paid"), 2)
        expense = round(sum(t["amount"] for t in txs if t["type"] == "expense" and t["status"] == "paid"), 2)
        pending_expense = round(sum(t["amount"] for t in txs if t["type"] == "expense" and t["status"] == "pending"), 2)

        tasks = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT * FROM tasks
                WHERE ({ag_where}) AND due_date = ?
                ORDER BY CASE status WHEN 'done' THEN 1 ELSE 0 END, id DESC
                """,
                [*ag_params, iso],
            ).fetchall()
        ]
        events = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT * FROM events
                WHERE ({ag_where})
                  AND (event_date = ? OR (is_recurring_yearly = 1 AND substr(event_date, 6, 5) = ?))
                ORDER BY event_time ASC, id DESC
                """,
                [*ag_params, iso, iso[5:]],
            ).fetchall()
        ]
        checkin_row = conn.execute(
            "SELECT * FROM daily_checkins WHERE user_id = ? AND date = ?",
            (user_id, iso),
        ).fetchone()
        contribs = [
            dict(r)
            for r in conn.execute(
                """
                SELECT c.*, g.title AS goal_title, COALESCE(u.nickname, 'Adriel') AS author_name
                FROM goal_contributions c
                JOIN goals g ON g.id = c.goal_id
                LEFT JOIN users u ON u.id = c.user_id
                WHERE c.date = ?
                ORDER BY c.id DESC
                """,
                (iso,),
            ).fetchall()
        ]
        return {
            "period": "daily",
            "scope": scope,
            "date": iso,
            "totals": {
                "income": income,
                "expense": expense,
                "pending_expense": pending_expense,
                "balance": round(income - expense, 2),
                "tx_count": len(txs),
            },
            "transactions": txs,
            "tasks": tasks,
            "events": events,
            "checkin": dict(checkin_row) if checkin_row else None,
            "goal_contributions": contribs,
        }

    if period == "weekly":
        week_start = ref_date - dt.timedelta(days=ref_date.weekday())
        week_end = week_start + dt.timedelta(days=6)
        start_iso = week_start.isoformat()
        end_iso = week_end.isoformat()

        txs = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT t.*, COALESCE(u.nickname, 'Adriel') AS author_name
                FROM transactions t
                LEFT JOIN users u ON u.id = t.user_id
                WHERE ({tx_where}) AND t.date >= ? AND t.date <= ?
                ORDER BY t.date DESC, t.id DESC
                """,
                [*tx_params, start_iso, end_iso],
            ).fetchall()
        ]
        task_rows = conn.execute(
            f"""
            SELECT due_date, status FROM tasks
            WHERE ({ag_where}) AND due_date >= ? AND due_date <= ?
            """,
            [*ag_params, start_iso, end_iso],
        ).fetchall()
        checkin_rows = conn.execute(
            "SELECT date, mood, energy FROM daily_checkins WHERE user_id = ? AND date >= ? AND date <= ?",
            (user_id, start_iso, end_iso),
        ).fetchall()
        checkins_by_day = {r["date"]: dict(r) for r in checkin_rows}

        days: list[dict[str, Any]] = []
        txs_by_day: dict[str, list[dict[str, Any]]] = {}
        for t in txs:
            txs_by_day.setdefault(t["date"], []).append(t)

        total_inc = 0.0
        total_exp = 0.0
        peak_day = start_iso
        peak_exp = -1.0

        for offset in range(7):
            d = week_start + dt.timedelta(days=offset)
            d_iso = d.isoformat()
            day_txs = txs_by_day.get(d_iso, [])
            d_inc = round(sum(t["amount"] for t in day_txs if t["type"] == "income" and t["status"] == "paid"), 2)
            d_exp = round(sum(t["amount"] for t in day_txs if t["type"] == "expense" and t["status"] == "paid"), 2)
            total_inc += d_inc
            total_exp += d_exp
            if d_exp > peak_exp:
                peak_exp = d_exp
                peak_day = d_iso

            d_tasks = [r for r in task_rows if r["due_date"] == d_iso]
            done_cnt = sum(1 for r in d_tasks if r["status"] == "done")
            open_cnt = len(d_tasks) - done_cnt
            chk = checkins_by_day.get(d_iso)

            days.append(
                {
                    "date": d_iso,
                    "label": WEEKDAY_SHORT_PT[d.weekday()],
                    "income": d_inc,
                    "expense": d_exp,
                    "balance": round(d_inc - d_exp, 2),
                    "tx_count": len(day_txs),
                    "tasks_done": done_cnt,
                    "tasks_open": open_cnt,
                    "mood": chk["mood"] if chk else None,
                    "transactions": day_txs,
                }
            )

        return {
            "period": "weekly",
            "scope": scope,
            "date": ref_date.isoformat(),
            "week_start": start_iso,
            "week_end": end_iso,
            "totals": {
                "income": round(total_inc, 2),
                "expense": round(total_exp, 2),
                "balance": round(total_inc - total_exp, 2),
                "daily_avg_expense": round(total_exp / 7.0, 2),
                "peak_day": peak_day,
                "tx_count": len(txs),
            },
            "days": days,
            "daily_groups": [d for d in reversed(days) if d["tx_count"] > 0 or d["mood"]],
        }

    # monthly
    year_month = ref_date.strftime("%Y-%m")
    prev_ref = (ref_date.replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
    fin = compute_financial_health(conn, year_month=year_month, user_id=user_id, scope=scope)
    prev_fin = compute_financial_health(conn, year_month=prev_ref, user_id=user_id, scope=scope)

    prev_exp = float(prev_fin["expense_paid"])
    curr_exp = float(fin["expense_paid"])
    delta_pct = round(((curr_exp - prev_exp) / prev_exp) * 100.0, 1) if prev_exp > 0 else 0.0

    txs = [
        dict(r)
        for r in conn.execute(
            f"""
            SELECT t.*, COALESCE(u.nickname, 'Adriel') AS author_name
            FROM transactions t
            LEFT JOIN users u ON u.id = t.user_id
            WHERE ({tx_where}) AND t.date LIKE ?
            ORDER BY t.date DESC, t.id DESC
            """,
            [*tx_params, f"{year_month}-%"],
        ).fetchall()
    ]
    checkin_rows = conn.execute(
        "SELECT date, mood, energy, highlights FROM daily_checkins WHERE user_id = ? AND date LIKE ?",
        (user_id, f"{year_month}-%"),
    ).fetchall()
    checkins_by_day = {r["date"]: dict(r) for r in checkin_rows}

    day_map: dict[str, list[dict[str, Any]]] = {}
    for t in txs:
        day_map.setdefault(t["date"], []).append(t)

    all_dates = sorted(set(day_map.keys()) | set(checkins_by_day.keys()), reverse=True)
    daily_history: list[dict[str, Any]] = []
    for d_iso in all_dates:
        d_txs = day_map.get(d_iso, [])
        d_inc = round(sum(t["amount"] for t in d_txs if t["type"] == "income" and t["status"] == "paid"), 2)
        d_exp = round(sum(t["amount"] for t in d_txs if t["type"] == "expense" and t["status"] == "paid"), 2)
        daily_history.append(
            {
                "date": d_iso,
                "income": d_inc,
                "expense": d_exp,
                "balance": round(d_inc - d_exp, 2),
                "tx_count": len(d_txs),
                "checkin": checkins_by_day.get(d_iso),
                "transactions": d_txs,
            }
        )

    goals_where, goals_params = agenda_scope_clause(user_id, scope)
    goal_rows = conn.execute(
        f"""
        SELECT * FROM goals
        WHERE ({goals_where}) AND status = 'active'
        ORDER BY id DESC
        LIMIT 8
        """,
        goals_params,
    ).fetchall()

    return {
        "period": "monthly",
        "scope": scope,
        "date": ref_date.isoformat(),
        "month": year_month,
        "finance_health": fin,
        "prev_month": {
            "month": prev_ref,
            "income": prev_fin["income_paid"],
            "expense": prev_exp,
            "expense_delta_pct": delta_pct,
        },
        "daily_history": daily_history,
        "goals_summary": [_goal_enriched(r, ref_date) for r in goal_rows],
        "charts": build_charts_payload(conn, user_id=user_id, scope=scope, ref_date_str=ref_date.isoformat()),
    }


def _shift_year_month(year: int, month: int, delta_months: int) -> tuple[int, int]:
    idx = year * 12 + (month - 1) + delta_months
    return idx // 12, (idx % 12) + 1


def build_charts_payload(
    conn: sqlite3.Connection,
    user_id: int,
    scope: str = "personal",
    ref_date_str: str | None = None,
) -> dict[str, Any]:
    ref_date = _parse_ref_date(ref_date_str)
    today = dt.date.today()
    scope = (scope or "personal").lower().strip()
    if scope not in {"personal", "couple", "all"}:
        scope = "personal"

    year_month = ref_date.strftime("%Y-%m")
    fin = compute_financial_health(conn, year_month=year_month, user_id=user_id, scope=scope)
    tx_where, tx_params = transaction_scope_clause(user_id, scope, alias="t")

    # 1. Pizza/Donut de Categorias
    cats = fin["categories"]
    total_cat_spent = sum(float(c["spent"]) for c in cats)
    category_breakdown: list[dict[str, Any]] = []
    for c in cats:
        spent = float(c["spent"])
        limit_val = float(c["limit"])
        if spent <= 0 and limit_val <= 0:
            continue
        share = round((spent / total_cat_spent) * 100.0, 1) if total_cat_spent > 0 else 0.0
        category_breakdown.append(
            {
                "category": c["category"],
                "spent": round(spent, 2),
                "limit": round(limit_val, 2),
                "share_pct": share,
                "over_budget": bool(c["over_budget"]),
            }
        )

    # 2. Tendência dos últimos 6 meses
    monthly_trend: list[dict[str, Any]] = []
    for offset in range(-5, 1):
        y, m = _shift_year_month(ref_date.year, ref_date.month, offset)
        ym = f"{y:04d}-{m:02d}"
        rows = conn.execute(
            f"""
            SELECT t.type, t.status, t.is_estimated, SUM(t.amount) AS total
            FROM transactions t
            WHERE ({tx_where}) AND t.date LIKE ?
            GROUP BY t.type, t.status, t.is_estimated
            """,
            [*tx_params, f"{ym}-%"],
        ).fetchall()
        inc = 0.0
        exp = 0.0
        est = 0.0
        for r in rows:
            val = float(r["total"] or 0.0)
            if r["type"] == "income" and r["status"] == "paid":
                inc += val
            elif r["type"] == "expense" and r["status"] == "paid":
                exp += val
            elif r["type"] == "expense" and r["status"] == "pending" and int(r["is_estimated"] or 0) == 1:
                est += val
        monthly_trend.append(
            {
                "month": ym,
                "label": MONTH_SHORT_PT[m],
                "income": round(inc, 2),
                "expense": round(exp, 2),
                "estimated": round(est, 2),
                "balance": round(inc - exp, 2),
            }
        )

    # 3. Queima diária acumulada no mês vs ritmo ideal
    days_in_month = calendar.monthrange(ref_date.year, ref_date.month)[1]
    if ref_date.year == today.year and ref_date.month == today.month:
        max_day = max(1, today.day)
    else:
        max_day = days_in_month

    day_rows = conn.execute(
        f"""
        SELECT substr(t.date, 9, 2) AS day_str, SUM(t.amount) AS total
        FROM transactions t
        WHERE ({tx_where}) AND t.type = 'expense' AND t.status = 'paid' AND t.date LIKE ?
        GROUP BY day_str
        """,
        [*tx_params, f"{year_month}-%"],
    ).fetchall()
    spent_by_day: dict[int, float] = {}
    for r in day_rows:
        try:
            d_num = int(r["day_str"])
            spent_by_day[d_num] = float(r["total"] or 0.0)
        except (TypeError, ValueError):
            pass

    budget_ceiling = sum(float(c["limit"]) for c in cats if float(c["limit"]) > 0)
    if budget_ceiling <= 0:
        budget_ceiling = float(fin["income_paid"] or 0.0)

    daily_cumulative: list[dict[str, Any]] = []
    running = 0.0
    for d_num in range(1, max_day + 1):
        day_spent = spent_by_day.get(d_num, 0.0)
        running += day_spent
        ideal = round((budget_ceiling * d_num) / days_in_month, 2) if budget_ceiling > 0 else 0.0
        daily_cumulative.append(
            {
                "day": d_num,
                "date": f"{year_month}-{d_num:02d}",
                "daily_expense": round(day_spent, 2),
                "cumulative_expense": round(running, 2),
                "ideal_pace": ideal,
            }
        )

    return {
        "month": year_month,
        "scope": scope,
        "category_breakdown": category_breakdown,
        "monthly_trend": monthly_trend,
        "daily_cumulative": daily_cumulative,
        "commitment_breakdown": {
            "income": fin["income_paid"],
            "paid_expense": fin["expense_paid"],
            "pending_confirmed": fin["pending_confirmed_total"],
            "estimated_pending": fin["estimated_total"],
            "balance": fin["balance"],
            "projected_balance": fin["projected_balance"],
            "budget_ceiling": round(budget_ceiling, 2),
            "score": fin["score"],
            "health_label": fin["health_label"],
        },
    }
