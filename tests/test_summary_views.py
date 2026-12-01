"""SCG-42 summary views: weekly and monthly totals per user and category."""
from datetime import date, timedelta

import pytest

from smartcash import auth, db, summaries
from smartcash import transactions as tx

PW = "secret123"
MONDAY = date(2026, 11, 2)
SUNDAY = MONDAY + timedelta(days=6)


def add(conn, uid, day, amount, category="Transport", currency="USD", tx_type="expense",
        change=0.0, change_currency=""):
    tx.add_transaction(conn, uid, tx.Transaction(day, tx_type, amount, currency, category, "Cash",
                                                 "", change, change_currency))


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "views.db")
    yield c
    c.close()


@pytest.fixture
def uid(conn):
    return auth.create_user(conn, "viewer1", PW, PW)


def test_views_exist(conn):
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='view'")}
    assert {"transactions_usd", "weekly_totals", "monthly_totals"} <= names


def test_weekly_totals_per_category_and_week_starting_monday(conn, uid):
    add(conn, uid, MONDAY, 2)
    add(conn, uid, SUNDAY, 3)                              # same week as Monday
    add(conn, uid, SUNDAY + timedelta(days=1), 10)         # next Monday: new week
    add(conn, uid, MONDAY, 5, "Groceries")
    add(conn, uid, MONDAY, 40, "Allowance", tx_type="income")
    rows = summaries.weekly(conn, uid)
    got = {(r["week_start"], r["tx_type"], r["category"]): (r["total_usd"], r["tx_count"])
           for r in rows}
    assert got == {
        ("2026-11-02", "expense", "Transport"): (5.0, 2),
        ("2026-11-02", "expense", "Groceries"): (5.0, 1),
        ("2026-11-02", "income", "Allowance"): (40.0, 1),
        ("2026-11-09", "expense", "Transport"): (10.0, 1),
    }


def test_monthly_totals_and_filters(conn, uid):
    add(conn, uid, date(2026, 10, 31), 7)
    add(conn, uid, date(2026, 11, 1), 3)
    add(conn, uid, date(2026, 11, 30), 4)
    add(conn, uid, date(2026, 11, 15), 6, "Groceries")
    rows = summaries.monthly(conn, uid, "2026-11", "2026-11", tx_type="expense")
    assert summaries.by_category(rows) == {"Transport": 7.0, "Groceries": 6.0}
    only = summaries.monthly(conn, uid, categories=["Transport"])
    assert [(r["month"], r["total_usd"]) for r in only] == [("2026-10", 7.0), ("2026-11", 7.0)]


def test_usd_uses_day_rate_and_subtracts_change(conn, uid):
    add(conn, uid, MONDAY, 41000, currency="KHR")
    add(conn, uid, MONDAY, 2.0, change=2000, change_currency="KHR")
    expected = sum(tx.spent_usd(r) for r in tx.filter_transactions(conn, uid))
    [row] = summaries.weekly(conn, uid)
    assert row["total_usd"] == pytest.approx(expected, abs=.01)


def test_each_user_sees_only_their_own_totals(conn, uid):
    other = auth.create_user(conn, "viewer2", PW, PW)
    add(conn, uid, MONDAY, 2)
    add(conn, other, MONDAY, 99)
    assert summaries.by_category(summaries.monthly(conn, uid)) == {"Transport": 2.0}
    assert summaries.by_category(summaries.monthly(conn, other)) == {"Transport": 99.0}


def test_views_match_row_by_row_totals_on_demo_data(conn, uid):
    tx.load_demo_data(conn, uid, n=80)
    rows = tx.filter_transactions(conn, uid)
    by_python = {}
    for r in rows:
        key = (r["tx_date"][:7], r["tx_type"], r["category"])
        by_python[key] = by_python.get(key, 0.0) + tx.spent_usd(r)
    by_view = {(r["month"], r["tx_type"], r["category"]): r["total_usd"]
               for r in summaries.monthly(conn, uid)}
    assert by_view.keys() == by_python.keys()
    for key, value in by_python.items():
        assert by_view[key] == pytest.approx(value, abs=.01), key
    weekly_sum = sum(r["total_usd"] for r in summaries.weekly(conn, uid))
    assert weekly_sum == pytest.approx(sum(by_view.values()), abs=.1)


def test_views_follow_edits_and_deletes(conn, uid):
    add(conn, uid, MONDAY, 2)
    tid = tx.filter_transactions(conn, uid)[0]["id"]
    tx.update_transaction(conn, uid, tid, tx.Transaction(MONDAY, "expense", 8, "USD",
                                                         "Transport", "Cash"))
    assert summaries.weekly(conn, uid)[0]["total_usd"] == 8.0
    tx.delete_transaction(conn, uid, tid)
    assert summaries.weekly(conn, uid) == []


def test_reconnecting_keeps_data_and_views(tmp_path):
    path = tmp_path / "again.db"
    c = db.connect(path)
    u = auth.create_user(c, "viewer3", PW, PW)
    add(c, u, MONDAY, 2)
    c.close()
    c = db.connect(path)                       # views are made again; data stays
    assert summaries.monthly(c, u)[0]["total_usd"] == 2.0
    c.close()
