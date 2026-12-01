"""SCG-79 Recurring transactions: weekly/monthly rules, added automatically, no duplicates."""
import os
from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from smartcash import auth, config, db, recurring, user_settings
from smartcash import transactions as tx

PW = "secret123"
PG_URL = os.environ.get("SMARTCASH_TEST_PG_URL")


def rent(start, amount=50):
    return tx.Transaction(start, "expense", amount, "USD", "Rent & utilities", "Cash", "rent")


@pytest.fixture(params=["sqlite", "postgres"])
def conn_uid(request, tmp_path):
    if request.param == "sqlite":
        conn = db.connect(tmp_path / "recurring.db")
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
    yield conn, auth.create_user(conn, "repeater", PW, PW)
    conn.close()


def dates(conn, uid):
    return sorted(r["tx_date"] for r in tx.filter_transactions(conn, uid))


# ---------------- SCG-259: entries created automatically ----------------
def test_weekly_rule_creates_one_entry_per_week(conn_uid):
    conn, uid = conn_uid
    recurring.add_rule(conn, uid, recurring.Rule(rent(date(2026, 11, 2), 5), "weekly"))
    assert recurring.run_due(conn, uid, today=date(2026, 11, 23)) == 4
    assert dates(conn, uid) == ["2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23"]


def test_monthly_rule_keeps_the_day_and_handles_short_months(conn_uid):
    conn, uid = conn_uid
    recurring.add_rule(conn, uid, recurring.Rule(rent(date(2026, 1, 31)), "monthly"))
    recurring.run_due(conn, uid, today=date(2026, 4, 30))
    assert dates(conn, uid) == ["2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30"]


def test_catches_up_later_without_duplicates(conn_uid):
    conn, uid = conn_uid
    recurring.add_rule(conn, uid, recurring.Rule(rent(date(2026, 9, 1)), "monthly"))
    assert recurring.run_due(conn, uid, today=date(2026, 9, 15)) == 1
    assert recurring.run_due(conn, uid, today=date(2026, 9, 15)) == 0       # run again: nothing new
    assert recurring.run_due(conn, uid, today=date(2026, 12, 1)) == 3       # Oct, Nov, Dec
    assert recurring.run_due(conn, uid, today=date(2026, 12, 1)) == 0
    assert len(dates(conn, uid)) == 4


def test_deleted_entry_is_not_created_again(conn_uid):
    conn, uid = conn_uid
    recurring.add_rule(conn, uid, recurring.Rule(rent(date(2026, 11, 1)), "monthly"))
    recurring.run_due(conn, uid, today=date(2026, 11, 1))
    tx.delete_transaction(conn, uid, tx.filter_transactions(conn, uid)[0]["id"])
    assert recurring.run_due(conn, uid, today=date(2026, 11, 20)) == 0
    assert tx.filter_transactions(conn, uid) == []


def test_stopped_rule_adds_nothing_more(conn_uid):
    conn, uid = conn_uid
    rule_id = recurring.add_rule(conn, uid, recurring.Rule(rent(date(2026, 11, 2), 5), "weekly"))
    recurring.run_due(conn, uid, today=date(2026, 11, 9))
    recurring.stop_rule(conn, uid, rule_id)
    assert recurring.run_due(conn, uid, today=date(2026, 12, 1)) == 0
    assert len(dates(conn, uid)) == 2
    assert recurring.list_rules(conn, uid) == []


def test_rules_are_per_user(conn_uid):
    conn, uid = conn_uid
    other = auth.create_user(conn, "other_repeater", PW, PW)
    rule_id = recurring.add_rule(conn, uid, recurring.Rule(rent(date(2026, 11, 1)), "monthly"))
    assert recurring.run_due(conn, other, today=date(2026, 12, 1)) == 0
    with pytest.raises(ValueError):
        recurring.stop_rule(conn, other, rule_id)


def test_entries_count_in_totals_and_are_labelled(conn_uid):
    conn, uid = conn_uid
    recurring.add_rule(conn, uid, recurring.Rule(rent(date(2026, 11, 1)), "monthly"))
    recurring.run_due(conn, uid, today=date(2026, 11, 30))
    row = tx.filter_transactions(conn, uid)[0]
    assert row["note"] == "Recurring: rent" and row["amount"] == 50 and row["tx_type"] == "expense"


# ---------------- SCG-258 rule form + validation ----------------
@pytest.mark.parametrize("bad, frequency", [
    (rent(date(2026, 11, 1), amount=0), "monthly"),
    (rent(date(2099, 1, 1)), "monthly"),                 # future start
    (rent(date(2026, 11, 1)), "daily"),                  # unknown frequency
])
def test_bad_rules_are_refused(conn_uid, bad, frequency):
    conn, uid = conn_uid
    with pytest.raises(ValueError):
        recurring.add_rule(conn, uid, recurring.Rule(bad, frequency))
    assert recurring.list_rules(conn, uid) == []


@pytest.fixture
def app_user(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    conn = db.connect()
    uid = auth.create_user(conn, "app_repeater", PW, PW)
    user_settings.skip(conn, uid)
    app = AppTest.from_file("../app.py", default_timeout=60)
    app.session_state["user"] = {"id": uid, "username": "app_repeater"}
    app.session_state["page"] = "Add transaction"
    return app, conn, uid


def test_add_recurring_in_the_app_then_stop_it(app_user):
    app, conn, uid = app_user
    app.run()
    app.number_input[0].set_value(5)
    next(s for s in app.selectbox if s.label == "Repeat").set_value("Every week")
    next(b for b in app.button if b.label == "Save transaction").click().run()
    assert not app.exception, app.exception
    assert any("added automatically" in i.value for i in app.info)
    assert len(tx.filter_transactions(conn, uid)) == 1            # this week's entry, once
    assert len(recurring.list_rules(conn, uid)) == 1
    app.run()                                                     # page opens again: no duplicate
    assert len(tx.filter_transactions(conn, uid)) == 1
    next(b for b in app.button if b.label == "Stop").click().run()
    assert not app.exception and recurring.list_rules(conn, uid) == []


def test_normal_save_still_adds_one_entry_and_no_rule(app_user):
    app, conn, uid = app_user
    app.run()
    app.number_input[0].set_value(3)
    next(b for b in app.button if b.label == "Save transaction").click().run()
    assert len(tx.filter_transactions(conn, uid)) == 1 and recurring.list_rules(conn, uid) == []
