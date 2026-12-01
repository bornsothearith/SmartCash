"""SQL-backed Sprint 4 dashboard analytics."""

from datetime import date, timedelta


def _totals(conn, user_id, start, end, categories=None):
    """Return income and spending in USD for one inclusive date period.

    categories (SCG-53): only count rows in these categories; empty/None = all."""
    categories = list(categories or [])
    cat_sql = (f" AND t.category IN ({','.join('?' * len(categories))})" if categories else "")
    # Same rule as rates.rate_used() (Transactions page, charts): the rate of that day,
    # else the latest earlier rate, else the FIRST NBC rate (SCG-55: was a fixed 4,100,
    # so KPI cards and charts disagreed for days before the first rate).
    rate = """COALESCE((SELECT e.khr_per_usd FROM exchange_rates e
                  WHERE e.rate_date <= t.tx_date
                  ORDER BY e.rate_date DESC LIMIT 1),
                 (SELECT e.khr_per_usd FROM exchange_rates e ORDER BY e.rate_date LIMIT 1),
                 4100.0)"""
    # SCG-157: spent = paid - change received back, both in USD at that day's rate.
    usd = f"""(CASE WHEN t.currency = 'USD' THEN t.amount ELSE t.amount / {rate} END
        - CASE WHEN t.change_amount = 0 THEN 0
               WHEN t.change_currency = 'USD' THEN t.change_amount
               ELSE t.change_amount / {rate} END)"""
    row = conn.execute(
        f"""SELECT
          COALESCE(SUM(CASE WHEN t.tx_type='income' THEN {usd} ELSE 0 END),0) AS income,
          COALESCE(SUM(CASE WHEN t.tx_type='expense' THEN {usd} ELSE 0 END),0) AS spending
        FROM transactions t
        WHERE t.user_id=? AND t.tx_date>=? AND t.tx_date<=?{cat_sql}""",
        (user_id, start.isoformat(), end.isoformat(), *categories),
    ).fetchone()
    return float(row["income"]), float(row["spending"])


def period_metrics(conn, user_id, start, end, categories=None):
    """Current KPIs and comparison with the immediately preceding equal period."""
    if end < start:
        raise ValueError("End date must be on or after start date.")
    days = (end - start).days + 1
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=days - 1)
    income, spending = _totals(conn, user_id, start, end, categories)
    old_income, old_spending = _totals(conn, user_id, previous_start, previous_end, categories)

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


def month_periods(today=None, months=12):
    """SCG-53 quick periods: [(label, start, end)] for 'Last 30 days' and recent months.

    The current month ends today, so it never reaches into the future."""
    today = today or date.today()
    periods = [("Last 30 days", today - timedelta(days=29), today)]
    first = today.replace(day=1)
    for _ in range(months):
        end = min(today, (first.replace(day=28) + timedelta(days=4)).replace(day=1)
                  - timedelta(days=1))
        periods.append((f"{first:%B %Y}", first, end))
        first = (first - timedelta(days=1)).replace(day=1)
    return periods
