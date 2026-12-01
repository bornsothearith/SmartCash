"""SCG-55 Dashboard accuracy checks: dashboard numbers == a direct SQL query.

The 7 numbers checked (list: docs/dashboard-accuracy.md):
  1. Income            (Overview KPI card)
  2. Spending          (Overview KPI card)
  3. Net cash flow     (Overview KPI card)
  4. Savings rate      (Overview KPI card)
  5. Spending per category  (Overview "Spending by category" bars, incl. "Other")
  6. Weekly spending   (Overview "Spending trend" line, every week)
  7. Number of transactions  (Transactions page)

The SQL below is written independently of the app code. It converts riel with the
NBC rate rule: the rate of that day, else the latest earlier rate, else the FIRST rate.
Runs on SQLite, and on PostgreSQL too when SMARTCASH_TEST_PG_URL is set (GitHub Actions).
"""
import os
from datetime import date, timedelta

import pytest

from smartcash import analytics, auth, db
from smartcash import transactions as tx
from smartcash.ui import charts

TODAY = date(2026, 12, 1)
PG_URL = os.environ.get("SMARTCASH_TEST_PG_URL")

# Independent SQL: USD per row = paid - change, each at the NBC rate rule above.
RATE = """COALESCE(
    (SELECT e.khr_per_usd FROM exchange_rates e WHERE e.rate_date <= t.tx_date
     ORDER BY e.rate_date DESC LIMIT 1),
    (SELECT e.khr_per_usd FROM exchange_rates e ORDER BY e.rate_date LIMIT 1))"""
USD = f"""(CASE WHEN t.currency = 'USD' THEN t.amount ELSE t.amount / {RATE} END
         - CASE WHEN t.change_amount = 0 THEN 0
                WHEN t.change_currency = 'USD' THEN t.change_amount
                ELSE t.change_amount / {RATE} END)"""


@pytest.fixture(params=["sqlite", "postgres"])
def conn_uid(request, tmp_path):
    if request.param == "sqlite":
        conn = db.connect(tmp_path / "accuracy.db")
    else:
        if not PG_URL:
            pytest.skip("set SMARTCASH_TEST_PG_URL to also check PostgreSQL")
        import psycopg
        from smartcash.database import connection
        with psycopg.connect(PG_URL, autocommit=True) as c:
            c.execute("DROP SCHEMA public CASCADE")
            c.execute("CREATE SCHEMA public")
        connection._pg_ready.clear()
        conn = connection.connect_postgres(PG_URL)
    uid = auth.create_user(conn, "accuracy", "secret123", "secret123")
    other = auth.create_user(conn, "someone_else", "secret123", "secret123")
    tx.reset_demo_data(conn, uid, today=TODAY)      # 3 months: USD + KHR + "change" rows
    tx.reset_demo_data(conn, other, today=TODAY)    # another user: must never be counted
    yield conn, uid
    conn.close()


def sql_totals(conn, uid, start, end):
    row = conn.execute(
        f"""SELECT COALESCE(SUM(CASE WHEN t.tx_type = 'income'  THEN {USD} END), 0) AS income,
                   COALESCE(SUM(CASE WHEN t.tx_type = 'expense' THEN {USD} END), 0) AS spending,
                   COUNT(*) AS n
            FROM transactions t
            WHERE t.user_id = ? AND t.tx_date >= ? AND t.tx_date <= ?""",
        (uid, start.isoformat(), end.isoformat())).fetchone()
    return float(row["income"]), float(row["spending"]), int(row["n"])


def app_rows(conn, uid, start, end):
    """Exactly what the Overview page does (_prepared_rows in app.py)."""
    rows = tx.filter_transactions(conn, uid, start, end)
    for r in rows:
        r["usd"] = tx.spent_usd(r)
    return rows


PERIODS = [
    (TODAY - timedelta(days=29), TODAY),          # "Last 30 days"
    (date(2026, 11, 1), date(2026, 11, 30)),      # a full month
    (TODAY - timedelta(days=90), TODAY),          # all demo data, incl. days before the first NBC rate
]


@pytest.mark.parametrize("start,end", PERIODS)
def test_kpi_cards_match_sql(conn_uid, start, end):
    conn, uid = conn_uid
    card = analytics.period_metrics(conn, uid, start, end)["current"]
    income, spending, _ = sql_totals(conn, uid, start, end)
    assert card["income"] == pytest.approx(income, abs=0.005)                    # 1
    assert card["spending"] == pytest.approx(spending, abs=0.005)                # 2
    assert card["net"] == pytest.approx(income - spending, abs=0.005)            # 3
    assert card["savings_rate"] == pytest.approx((income - spending) / income * 100, abs=0.01)  # 4


@pytest.mark.parametrize("start,end", PERIODS)
def test_category_bars_match_sql(conn_uid, start, end):
    conn, uid = conn_uid
    bars = charts.top_categories_with_other(app_rows(conn, uid, start, end), limit=7)
    per_cat = {r["category"]: float(r["usd"]) for r in conn.execute(
        f"""SELECT t.category, SUM({USD}) AS usd FROM transactions t
            WHERE t.user_id = ? AND t.tx_type = 'expense' AND t.tx_date >= ? AND t.tx_date <= ?
            GROUP BY t.category""", (uid, start.isoformat(), end.isoformat()))}
    shown = dict(zip(bars.category, bars.usd))
    named = {c: v for c, v in shown.items() if c != "Other"}
    for cat, usd in named.items():                                               # 5
        assert usd == pytest.approx(per_cat[cat], abs=0.01), cat
    other_sql = sum(v for c, v in per_cat.items() if c not in named)
    assert shown.get("Other", 0) == pytest.approx(other_sql, abs=0.01)
    assert sum(shown.values()) == pytest.approx(sum(per_cat.values()), abs=0.02)


def test_weekly_trend_matches_sql(conn_uid):
    conn, uid = conn_uid
    start, end = TODAY - timedelta(days=55), TODAY
    trend = charts.spending_trend(app_rows(conn, uid, start, end), start, end)
    for _, week in trend.iterrows():                                             # 6
        monday = week.week_start.date()
        lo, hi = max(monday, start), min(monday + timedelta(days=6), end)
        (_, spending, _) = sql_totals(conn, uid, lo, hi)
        assert week.usd == pytest.approx(spending, abs=0.01), monday


@pytest.mark.parametrize("start,end", PERIODS)
def test_transaction_count_matches_sql(conn_uid, start, end):
    conn, uid = conn_uid
    shown = len(tx.filter_transactions(conn, uid, start, end))                   # 7
    assert shown == sql_totals(conn, uid, start, end)[2] > 0
