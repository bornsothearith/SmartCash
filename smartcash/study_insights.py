"""SCG-54 group-level study insights, built from aggregated data only.

Everything here combines all users' REAL expenses. Results are averages and
shares for the whole group: no usernames, user ids, notes or single
transactions ever leave this module.

SCG-29: fake data is never used for findings. Rows with is_demo = 1 are left
out: the "Add demo data" button and imported synthetic files (source=synthetic)
both create such rows.
"""
from datetime import date, timedelta

import pandas as pd

from smartcash import transactions as tx

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def group_expenses(conn):
    """(frame with tx_date, category, usd; number of people with REAL expenses).

    Demo and synthetic rows (is_demo = 1) are never part of the findings (SCG-29)."""
    rows = conn.execute(
        "SELECT user_id, tx_date, amount, currency, change_amount, change_currency, category "
        "FROM transactions "
        "WHERE tx_type='expense' AND user_id IS NOT NULL AND is_demo = 0"
    ).fetchall()
    if not rows:
        return pd.DataFrame(columns=["tx_date", "category", "usd"]), 0
    records = [dict(r) for r in rows]
    frame = pd.DataFrame(records)
    frame["usd"] = [tx.spent_usd(r) for r in records]          # paid - change (SCG-157)
    frame["tx_date"] = [date.fromisoformat(str(d)[:10]) for d in frame.tx_date]
    people = frame.user_id.nunique()
    return frame[["tx_date", "category", "usd"]], int(people)


def daily_spending(frame, people):
    """Spending per person for EVERY day from the first to the last expense (0 when none)."""
    first, last = frame.tx_date.min(), frame.tx_date.max()
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    totals = frame.groupby("tx_date").usd.sum()
    daily = pd.DataFrame({"day": days,
                          "usd": [float(totals.get(d, 0.0)) / people for d in days]})
    daily["day_type"] = ["Weekend" if d.weekday() >= 5 else "Weekday" for d in days]
    return daily


# Kept for older modules that used the private name.
_daily = daily_spending


def payday_curve(frame, people):
    """Average spending per person for each day of the month (1-31)."""
    if frame.empty or not people:
        return pd.DataFrame(columns=["day_of_month", "usd"])
    daily = daily_spending(frame, people)
    daily["day_of_month"] = [d.day for d in daily.day]
    out = daily.groupby("day_of_month", as_index=False).usd.mean()
    out["usd"] = out.usd.round(2)
    return out


def weekday_vs_weekend(frame, people):
    """Average spending per person on one weekday and on one weekend day."""
    if frame.empty or not people:
        return pd.DataFrame(columns=["day_type", "usd"])
    daily = daily_spending(frame, people)
    out = daily.groupby("day_type", as_index=False).usd.mean()
    out["usd"] = out.usd.round(2)
    return out.set_index("day_type").reindex(["Weekday", "Weekend"]).fillna(0).reset_index()


def category_share(frame):
    """Each category's share of all group spending, biggest first."""
    if frame.empty:
        return pd.DataFrame(columns=["category", "usd", "share_percent"])
    out = frame.groupby("category", as_index=False).usd.sum().sort_values("usd", ascending=False)
    out["share_percent"] = (out.usd / out.usd.sum() * 100).round(1)
    out["usd"] = out.usd.round(2)
    return out.reset_index(drop=True)
