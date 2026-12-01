"""SCG-56 monthly category budgets, saved in the database per user and month.

Free users may set up to FREE_BUDGET_LIMIT budgets in one month; Premium has no
limit (SCG-64). Changing the limit of a category that already has a budget that
month does not count again.
"""
from datetime import date

from smartcash.plans import FREE_BUDGET_LIMIT
from smartcash.validation import EXPENSE_CATEGORIES


def month_key(day):
    """'2026-11' for any date in November 2026."""
    return f"{day.year:04d}-{day.month:02d}"


def month_start(key):
    year, month = (int(part) for part in key.split("-"))
    return date(year, month, 1)


def month_end(key):
    start = month_start(key)
    nxt = date(start.year + start.month // 12, start.month % 12 + 1, 1)
    return date.fromordinal(nxt.toordinal() - 1)


def list_budgets(conn, user_id, month):
    """{category: limit_usd} for one user and month, in the order they were added."""
    rows = conn.execute(
        "SELECT category, limit_usd FROM budgets WHERE user_id=? AND month=? ORDER BY id",
        (user_id, month),
    ).fetchall()
    return {r["category"]: float(r["limit_usd"]) for r in rows}


def save_budget(conn, user_id, month, category, limit_usd, max_budgets=FREE_BUDGET_LIMIT):
    """Create or update one budget. Raises ValueError for bad input or one budget too many.

    max_budgets: the plan's monthly limit (None = no limit, Premium)."""
    if category not in EXPENSE_CATEGORIES:
        raise ValueError("Choose a spending category.")
    limit_usd = round(float(limit_usd), 2)
    if limit_usd <= 0:
        raise ValueError("The monthly limit must be more than $0.")
    existing = list_budgets(conn, user_id, month)
    if max_budgets is not None and category not in existing and len(existing) >= max_budgets:
        raise ValueError(f"Free accounts can set up to {max_budgets} budgets a month. "
                         "Remove one, or switch to Premium for no limit.")
    conn.execute(
        "INSERT INTO budgets (user_id, month, category, limit_usd) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (user_id, month, category) DO UPDATE SET limit_usd=excluded.limit_usd",
        (user_id, month, category, limit_usd),
    )
    conn.commit()


def delete_budget(conn, user_id, month, category):
    conn.execute("DELETE FROM budgets WHERE user_id=? AND month=? AND category=?",
                 (user_id, month, category))
    conn.commit()


def spent_by_category(conn, user_id, month, today=None):
    """{category: USD spent} in one month up to today, paid minus change (SCG-157)."""
    from smartcash import transactions as tx
    today = today or date.today()
    start, end = month_start(month), min(month_end(month), today)
    if start > today:
        return {}
    spent = {}
    for row in tx.filter_transactions(conn, user_id, start, end, tx_types=["expense"]):
        spent[row["category"]] = spent.get(row["category"], 0.0) + tx.spent_usd(row)
    return spent


# ---------------- SCG-66: Premium overspending alerts ----------------
ALERT_LEVELS = (100, 80)          # percent of a budget; the highest level reached wins


def alerts(spent, saved, month):
    """One alert per budget that has reached 80% or 100%, worst first.

    spent: {category: USD}; saved: {category: limit USD} (from list_budgets).
    Each alert: category, level (80 or 100), spent, limit, percent and a reason."""
    found = []
    for category, limit in saved.items():
        amount = round(float(spent.get(category, 0.0)), 2)
        percent = amount / limit * 100 if limit else 0
        level = next((lv for lv in ALERT_LEVELS if percent >= lv), None)
        if level is None:
            continue
        found.append({"category": category, "level": level, "spent": amount, "limit": limit,
                      "percent": percent,
                      "reason": _reason(category, amount, limit, percent, level, month)})
    return sorted(found, key=lambda a: (-a["level"], -a["percent"]))


def _reason(category, amount, limit, percent, level, month):
    when = f"{month_start(month):%B %Y}"
    used = f"You spent ${amount:,.2f} on {category} in {when}, {percent:.0f}% of your ${limit:,.2f} budget."
    if level == 100:
        over = amount - limit
        return used + (f" That is ${over:,.2f} over budget." if over > 0.004
                       else " You have used all of it.")
    return used + f" That is past 80%. ${limit - amount:,.2f} left."


def new_alerts(before, after):
    """Alerts in `after` that are new or a higher level than in `before` (just crossed)."""
    old = {a["category"]: a["level"] for a in before}
    return [a for a in after if a["level"] > old.get(a["category"], 0)]


def status(spent, limit_usd):
    """(label, colour, filled share 0..1) for one budget bar."""
    ratio = spent / limit_usd if limit_usd else 0
    if spent > limit_usd:
        return "Over budget", "red", 1.0
    if ratio >= .8:
        return "Watch", "orange", ratio
    return "On track", "green", ratio
