"""SQL-backed Sprint 4 dashboard analytics."""

from datetime import timedelta


def _totals(conn, user_id, start, end):
    """Return income and spending in USD for one inclusive date period."""
    usd = """CASE WHEN t.currency = 'USD' THEN t.amount ELSE t.amount /
        COALESCE((SELECT e.khr_per_usd FROM exchange_rates e
                  WHERE e.rate_date <= t.tx_date
                  ORDER BY e.rate_date DESC LIMIT 1), 4100.0) END"""
    row = conn.execute(
        f"""SELECT
          COALESCE(SUM(CASE WHEN t.tx_type='income' THEN {usd} ELSE 0 END),0) AS income,
          COALESCE(SUM(CASE WHEN t.tx_type='expense' THEN {usd} ELSE 0 END),0) AS spending
        FROM transactions t
        WHERE t.user_id=? AND t.tx_date>=? AND t.tx_date<=?""",
        (user_id, start.isoformat(), end.isoformat()),
    ).fetchone()
    return float(row["income"]), float(row["spending"])


def period_metrics(conn, user_id, start, end):
    """Current KPIs and comparison with the immediately preceding equal period."""
    if end < start:
        raise ValueError("End date must be on or after start date.")
    days = (end - start).days + 1
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=days - 1)
    income, spending = _totals(conn, user_id, start, end)
    old_income, old_spending = _totals(conn, user_id, previous_start, previous_end)

    def values(inc, spent):
        net = inc - spent
        savings = (net / inc * 100) if inc else 0.0
        return {"income": inc, "spending": spent, "net": net, "savings_rate": savings}

    current, previous = values(income, spending), values(old_income, old_spending)
    return {
        "current": current,
        "previous": previous,
        "change": {key: current[key] - previous[key] for key in current},
        "previous_start": previous_start,
        "previous_end": previous_end,
    }


def change_text(change, *, percentage_points=False):
    """Accessible arrow-and-words comparison used below each KPI."""
    if abs(change) < 0.005:
        return "→ No change vs previous period"
    arrow, word = ("↑", "Higher") if change > 0 else ("↓", "Lower")
    amount = f"{abs(change):.1f} percentage points" if percentage_points else f"${abs(change):,.2f}"
    return f"{arrow} {word} by {amount} vs previous period"
