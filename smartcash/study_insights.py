"""SCG-54 group-level study insights, built from aggregated data only.

Everything here combines all users' transactions (demo rows included in the
charts, excluded by default from full-diary study tests). Results are averages,
shares and anonymous person-day series: no usernames, user ids, notes or single
transactions ever leave this module.
Everything here combines all users' REAL expenses. Results are averages and
shares for the whole group: no usernames, user ids, notes or single
transactions ever leave this module.

SCG-29: fake data is never used for findings. Rows with is_demo = 1 are left
out: the "Add demo data" button and imported synthetic files (source=synthetic)
both create such rows.
"""
from bisect import bisect_right
from datetime import date, timedelta

import pandas as pd

from smartcash import outliers, transactions as tx

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
POST_PAYDAY_WINDOW_DAYS = 3     # day income arrives (day 0) + next 2 days
FULL_DIARY_MIN_DAYS = 42        # 6 full weeks (after Week 6)
POST_PAYDAY = "Post-payday"
OTHER_DAYS = "Other days"


def _parse_date(value):
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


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
    frame["tx_date"] = [_parse_date(d) for d in frame.tx_date]
    people = frame.user_id.nunique()
    return frame[["tx_date", "category", "usd"]], int(people)


def group_diary_transactions(conn, *, include_demo=False, clean_outliers=True):
    """Anonymized group income + expenses for study tests (real diary by default).

    Returns ``(frame, people)`` where ``frame`` has columns
    ``participant, tx_date, tx_type, category, usd``.
    """
    demo_sql = "" if include_demo else " AND COALESCE(is_demo, 0) = 0"
    rows = conn.execute(
        "SELECT user_id, tx_date, tx_type, amount, currency, "
        "change_amount, change_currency, category "
        "FROM transactions "
        f"WHERE user_id IS NOT NULL AND tx_type IN ('income', 'expense'){demo_sql}"
    ).fetchall()
    columns = ["participant", "tx_date", "tx_type", "category", "usd"]
    if not rows:
        return pd.DataFrame(columns=columns), 0
    records = [dict(r) for r in rows]
    frame = pd.DataFrame(records)
    user_map = {uid: f"P{i + 1}" for i, uid in enumerate(sorted(set(frame.user_id)))}
    frame["participant"] = [user_map[uid] for uid in frame.user_id]
    frame["usd"] = [tx.spent_usd(r) for r in records]
    frame["tx_date"] = [_parse_date(d) for d in frame.tx_date]
    if clean_outliers:
        expenses = frame[frame.tx_type == "expense"]
        incomes = frame[frame.tx_type == "income"]
        if not expenses.empty:
            expenses = outliers.clean(expenses)
        frame = pd.concat([expenses, incomes], ignore_index=True)
    people = frame["participant"].nunique()
    return frame[columns].reset_index(drop=True), int(people)


def payday_daily_spending(frame, *, window_days=POST_PAYDAY_WINDOW_DAYS):
    """Per-person daily spending labelled Post-payday vs Other days.

    A day is Post-payday if it falls 0..window_days-1 days after that
    participant's most recent income transaction. Days with no spending count as 0.
    Participants without any recorded income are skipped because they have no
    payday anchor.
    """
    if window_days < 1:
        raise ValueError("window_days must be at least 1.")
    columns = ["participant", "day", "usd", "window", "days_since_income"]
    if frame.empty:
        return pd.DataFrame(columns=columns)

    work = frame.copy()
    if "participant" not in work.columns:
        work["participant"] = "P1"
    work["tx_date"] = [_parse_date(d) for d in work.tx_date]

    daily_rows = []
    for participant, rows in work.groupby("participant", sort=True):
        income_dates = sorted({_parse_date(d) for d in rows.loc[rows.tx_type == "income", "tx_date"]})
        if not income_dates:
            continue
        first, last = rows.tx_date.min(), rows.tx_date.max()
        totals = rows.loc[rows.tx_type == "expense"].groupby("tx_date").usd.sum()
        for offset in range((last - first).days + 1):
            day = first + timedelta(days=offset)
            idx = bisect_right(income_dates, day) - 1
            since = (day - income_dates[idx]).days if idx >= 0 else None
            window = POST_PAYDAY if (since is not None and since < window_days) else OTHER_DAYS
            daily_rows.append({
                "participant": participant,
                "day": day,
                "usd": float(totals.get(day, 0.0)),
                "window": window,
                "days_since_income": since,
            })
    return pd.DataFrame(daily_rows, columns=columns)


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
