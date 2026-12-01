"""SCG-157 mixed-currency payment: pay in one currency, get change in the other.

Spent = paid - change, each converted to USD with that day's NBC rate.
"""
import sqlite3
from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from smartcash import analytics, auth, config, db, rates
from smartcash import study_insights as study
from smartcash import transactions as tx

PW = "secret123"
DAY = date(2026, 11, 2)


def rate():
    return rates.rate_used(DAY).khr_per_usd


def payment(amount, currency, change=0.0, change_currency="", tx_type="expense",
            category="Food & drinks"):
    return tx.Transaction(DAY, tx_type, amount, currency, category, "Cash", "",
                          change, change_currency)


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "mixed.db")
    yield c
    c.close()


@pytest.fixture
def uid(conn):
    return auth.create_user(conn, "mixer1", PW, PW)


def saved(conn, uid):
    return tx.filter_transactions(conn, uid)[0]


# ---------------- the two directions the ticket asks for ----------------
def test_usd_paid_khr_change(conn, uid):
    tx.add_transaction(conn, uid, payment(2.00, "USD", 2000, "KHR"))
    row = saved(conn, uid)
    assert (row["amount"], row["currency"]) == (2.0, "USD")          # one entry holds both
    assert (row["change_amount"], row["change_currency"]) == (2000, "KHR")
    expected = 2.00 - 2000 / rate()
    assert tx.spent_usd(row) == pytest.approx(expected)
    assert tx.amount_text(row) == f"Paid $2.00, change 2,000 KHR = ${expected:,.2f}"


def test_khr_paid_usd_change(conn, uid):
    tx.add_transaction(conn, uid, payment(50000, "KHR", 5.00, "USD"))
    row = saved(conn, uid)
    expected = 50000 / rate() - 5.00
    assert tx.spent_usd(row) == pytest.approx(expected)
    assert tx.amount_text(row) == f"Paid 50,000 KHR, change $5.00 = ${expected:,.2f}"


def test_ticket_example_at_4100_khr_per_usd(monkeypatch):
    """'Paid $2.00, change 2,000 KHR = $1.51' from the ticket, at 4,100 KHR = $1."""
    monkeypatch.setattr(rates, "rate_used", lambda d: rates.RateUsed(4100.0, d, False))
    row = {"amount": 2.0, "currency": "USD", "change_amount": 2000, "change_currency": "KHR",
           "tx_date": DAY}
    assert tx.amount_text(row) == "Paid $2.00, change 2,000 KHR = $1.51"


def test_no_change_looks_like_before(conn, uid):
    tx.add_transaction(conn, uid, payment(3.5, "USD"))
    row = saved(conn, uid)
    assert row["change_amount"] == 0 and row["change_currency"] is None
    assert tx.spent_usd(row) == pytest.approx(3.5) and tx.amount_text(row) == "3.50 USD"


# ---------------- every total uses paid - change ----------------
def test_dashboard_totals_subtract_change(conn, uid):
    tx.add_transaction(conn, uid, payment(2.00, "USD", 2000, "KHR"))
    tx.add_transaction(conn, uid, payment(50000, "KHR", 5.00, "USD"))
    expected = (2.00 - 2000 / rate()) + (50000 / rate() - 5.00)
    spending = analytics.period_metrics(conn, uid, DAY, DAY)["current"]["spending"]
    assert spending == pytest.approx(expected, abs=0.01)


def test_study_insights_subtract_change(conn, uid):
    tx.add_transaction(conn, uid, payment(2.00, "USD", 2000, "KHR"))
    frame, people = study.group_expenses(conn)
    assert people == 1 and frame.usd.iloc[0] == pytest.approx(2.00 - 2000 / rate())


# ---------------- validation ----------------
@pytest.mark.parametrize("bad,message", [
    (payment(2.00, "USD", 9000, "KHR"), "less than the amount paid"),     # ~$2.2 back on $2
    (payment(2.00, "USD", 2.00, "USD"), "less than the amount paid"),
    (payment(2.00, "USD", -1, "KHR"), "can't be negative"),
    (payment(2.00, "USD", 1500.5, "KHR"), "whole number"),
    (payment(2.00, "USD", 500, ""), "Change currency"),
    (payment(10, "USD", 1, "USD", tx_type="income", category="Allowance"), "Only expenses"),
])
def test_bad_change_is_rejected(conn, uid, bad, message):
    problems = tx.validate_transaction(bad)
    assert any(message in p for p in problems), problems
    with pytest.raises(ValueError):
        tx.add_transaction(conn, uid, bad)


def test_edit_can_add_and_remove_change(conn, uid):
    tid = tx.add_transaction(conn, uid, payment(2.00, "USD"))
    tx.update_transaction(conn, uid, tid, payment(2.00, "USD", 2000, "KHR"))
    assert saved(conn, uid)["change_amount"] == 2000
    tx.update_transaction(conn, uid, tid, payment(2.00, "USD"))
    row = saved(conn, uid)
    assert row["change_amount"] == 0 and row["change_currency"] is None


def test_old_database_gets_change_columns(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "user_id INTEGER, tx_date TEXT NOT NULL, tx_type TEXT NOT NULL, "
                "amount REAL NOT NULL, currency TEXT NOT NULL, category TEXT NOT NULL, "
                "payment_method TEXT NOT NULL, note TEXT DEFAULT '', is_demo INTEGER DEFAULT 0, "
                "created_at TEXT)")
    old.execute("INSERT INTO transactions (tx_date, tx_type, amount, currency, category, "
                "payment_method) VALUES ('2026-11-01', 'expense', 1, 'USD', 'Other', 'Cash')")
    old.commit()
    old.close()
    c = db.connect(path)
    row = dict(c.execute("SELECT change_amount, change_currency FROM transactions").fetchone())
    assert row == {"change_amount": 0, "change_currency": None}
    c.close()


# ---------------- the app ----------------
@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    return AppTest.from_file("../app.py", default_timeout=30)


def test_add_page_saves_change_and_list_shows_both_currencies(app):
    c = db.connect()
    user_id = auth.create_user(c, "mixer2", PW, PW)
    app.session_state["user"] = {"id": user_id, "username": "mixer2"}
    app.session_state["page"] = "Add transaction"
    app.run()
    assert app.radio(key="add-change-cur").value == "KHR"     # paying USD -> change in KHR
    next(n for n in app.number_input if n.label == "Amount (USD)").set_value(2.0)
    next(n for n in app.number_input if n.label.startswith("Change received (KHR")).set_value(2000)
    next(b for b in app.button if b.label == "Save transaction").click().run()
    assert not app.exception
    assert any("change 2,000 KHR" in s.value for s in app.success)
    row = tx.filter_transactions(c, user_id)[0]
    assert (row["change_amount"], row["change_currency"]) == (2000, "KHR")

    app.sidebar.radio[0].set_value("Transactions").run()
    page = " ".join(m.value for m in app.main.markdown)
    assert "Paid $2.00, change 2,000 KHR = $" in page


def test_income_has_no_change_box(app):
    c = db.connect()
    user_id = auth.create_user(c, "mixer3", PW, PW)
    app.session_state["user"] = {"id": user_id, "username": "mixer3"}
    app.session_state["page"] = "Add transaction"
    app.run()
    next(r for r in app.radio if r.label == "Transaction type").set_value("income").run()
    assert not any(n.label.startswith("Change received") for n in app.number_input)
