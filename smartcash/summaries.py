"""SCG-42 weekly and monthly totals per user and category, read from database views.

The views (weekly_totals, monthly_totals, built on transactions_usd) add up the
USD amounts inside the database, so a dashboard reads a handful of summary rows
instead of every transaction. Each row: user_id, week_start / month, tx_type,
category, total_usd, tx_count. Spent = paid - change (SCG-157), at the NBC rate
of the transaction's day.
"""


def _read(conn, view, period_col, user_id, start, end, tx_type, categories):
    sql = f"SELECT {period_col}, tx_type, category, total_usd, tx_count FROM {view} WHERE user_id = ?"
    params = [user_id]
    if start is not None:
        sql += f" AND {period_col} >= ?"
        params.append(start)
    if end is not None:
        sql += f" AND {period_col} <= ?"
        params.append(end)
    if tx_type:
        sql += " AND tx_type = ?"
        params.append(tx_type)
    if categories:
        sql += f" AND category IN ({','.join('?' * len(categories))})"
        params += list(categories)
    sql += f" ORDER BY {period_col}, tx_type, total_usd DESC"
    return [{**dict(r), "total_usd": float(r["total_usd"]), "tx_count": int(r["tx_count"])}
            for r in conn.execute(sql, params)]


def weekly(conn, user_id, start=None, end=None, tx_type=None, categories=None):
    """Rows from weekly_totals. start/end: dates; a week counts when its Monday is in range."""
    return _read(conn, "weekly_totals", "week_start", user_id,
                 start.isoformat() if start else None, end.isoformat() if end else None,
                 tx_type, categories)


def monthly(conn, user_id, start=None, end=None, tx_type=None, categories=None):
    """Rows from monthly_totals. start/end: month keys like '2026-11' (inclusive)."""
    return _read(conn, "monthly_totals", "month", user_id, start, end, tx_type, categories)


def by_category(rows):
    """{category: total USD} from summary rows."""
    totals = {}
    for row in rows:
        totals[row["category"]] = totals.get(row["category"], 0.0) + row["total_usd"]
    return totals
