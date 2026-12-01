"""SCG-66 Premium overspending alerts: an alert with the reason at 80% and 100% of a budget."""
from datetime import date, timedelta

import pytest
from streamlit.testing.v1 import AppTest

from smartcash import auth, budgets, config, db, plans
from smartcash import transactions as tx

PW = "secret123"
MONTH = "2026-11"
LOCK = "class='sc-lock'"


def expense(amount, category="Transport", day=None, change=0.0, change_currency=""):
    return tx.Transaction(day or date.today(), "expense", amount, "USD", category, "Cash", "",
                          change, change_currency)


# ---------------- the rule ----------------
def test_no_alert_below_80_percent():
    assert budgets.alerts({"Transport": 39.99}, {"Transport": 50.0}, MONTH) == []
    assert budgets.alerts({}, {"Transport": 50.0}, MONTH) == []


def test_alert_at_80_percent_with_reason():
    [alert] = budgets.alerts({"Transport": 42.0}, {"Transport": 50.0}, MONTH)
    assert (alert["level"], alert["category"]) == (80, "Transport")
    assert alert["reason"] == ("You spent $42.00 on Transport in November 2026, 84% of your "
                               "$50.00 budget. That is past 80%. $8.00 left.")


def test_alert_at_exactly_100_percent():
    [alert] = budgets.alerts({"Transport": 50.0}, {"Transport": 50.0}, MONTH)
    assert alert["level"] == 100 and alert["reason"].endswith("You have used all of it.")


def test_alert_over_budget_says_by_how_much():
    [alert] = budgets.alerts({"Transport": 55.0}, {"Transport": 50.0}, MONTH)
    assert alert["level"] == 100
    assert "110% of your $50.00 budget. That is $5.00 over budget." in alert["reason"]


def test_worst_alert_comes_first_and_only_budgets_count():
    found = budgets.alerts({"Transport": 45, "Food & drinks": 30, "Shopping": 99},
                           {"Transport": 50, "Food & drinks": 25}, MONTH)
    assert [(a["category"], a["level"]) for a in found] == [("Food & drinks", 100),
                                                           ("Transport", 80)]


def test_new_alerts_only_when_a_level_is_crossed():
    at_80 = budgets.alerts({"Transport": 41}, {"Transport": 50}, MONTH)
    still_80 = budgets.alerts({"Transport": 45}, {"Transport": 50}, MONTH)
    at_100 = budgets.alerts({"Transport": 51}, {"Transport": 50}, MONTH)
    assert budgets.new_alerts([], at_80) == at_80
    assert budgets.new_alerts(at_80, still_80) == []
    assert budgets.new_alerts(still_80, at_100) == at_100


# ---------------- spending used for the alert ----------------
@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "alerts.db")
    yield c
    c.close()


def test_spent_by_category_counts_this_month_expenses_minus_change(conn):
    uid = auth.create_user(conn, "alerter1", PW, PW)
    day = date(2026, 11, 10)
    tx.add_transaction(conn, uid, expense(10, day=day))
    tx.add_transaction(conn, uid, expense(5, day=day, change=1, change_currency="USD"))
    tx.add_transaction(conn, uid, expense(99, day=date(2026, 10, 31)))           # other month
    tx.add_transaction(conn, uid, tx.Transaction(day, "income", 50, "USD", "Allowance", "Cash"))
    assert budgets.spent_by_category(conn, uid, MONTH, today=date(2026, 11, 30)) == {
        "Transport": 14.0}
    assert budgets.spent_by_category(conn, uid, "2026-12", today=date(2026, 11, 30)) == {}


def test_plans_page_lists_alerts_as_built():
    rows = {r["Feature"]: r["Your plan"] for r in plans.feature_rows(plans.PREMIUM)}
    assert rows["Overspending alerts (80% and 100%)"] == "Yes"


# ---------------- the app ----------------
@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    return AppTest.from_file("../app.py", default_timeout=30)


def setup_user(app, name, spent=None, limit=50.0):
    """A user with a Transport budget this month and `spent` USD already spent."""
    c = db.connect()
    uid = auth.create_user(c, name, PW, PW)
    budgets.save_budget(c, uid, budgets.month_key(date.today()), "Transport", limit)
    if spent:
        tx.add_transaction(c, uid, expense(spent))
    app.session_state["user"] = {"id": uid, "username": name}
    return c, uid


def premium(app):
    app.sidebar.toggle(key="premium_demo").set_value(True).run()


def go(app, page):
    app.run()
    app.sidebar.radio[0].set_value(page).run()
    assert not app.exception, app.exception


def test_premium_budgets_page_shows_80_and_100_alerts(app):
    c, uid = setup_user(app, "alerter2", spent=42)
    budgets.save_budget(c, uid, budgets.month_key(date.today()), "Groceries", 10)
    tx.add_transaction(c, uid, expense(12, "Groceries"))
    go(app, "Budgets")
    premium(app)
    assert "Groceries budget: 100% reached." in app.error[0].value
    assert "\\$2.00 over budget" in app.error[0].value
    assert "Transport budget: 80% reached." in app.warning[0].value
    assert "\\$8.00 left" in app.warning[0].value


def test_free_budgets_page_has_no_alert_but_shows_the_lock(app):
    setup_user(app, "alerter3", spent=45)
    go(app, "Budgets")
    assert not app.warning and not app.error
    assert LOCK in " ".join(m.value for m in app.main.markdown)


def test_no_alert_when_under_80_percent(app):
    setup_user(app, "alerter4", spent=10)
    go(app, "Budgets")
    premium(app)
    assert not app.warning and not app.error


def test_premium_overview_shows_this_months_alert(app):
    setup_user(app, "alerter5", spent=60)
    go(app, "Overview")
    premium(app)
    assert any("Transport budget: 100% reached." in e.value for e in app.error)


def add(app, amount):
    next(n for n in app.number_input if n.label == "Amount (USD)").set_value(amount)
    next(s for s in app.selectbox if s.label == "Category").set_value("Transport")
    next(b for b in app.button if b.label == "Save transaction").click().run()
    assert not app.exception, app.exception


def test_adding_an_expense_alerts_when_it_crosses_80_then_100(app):
    setup_user(app, "alerter6", spent=30)
    go(app, "Add transaction")
    premium(app)
    add(app, 12)                     # $42 of $50 -> crosses 80%
    assert "Transport budget: 80% reached." in app.warning[0].value
    add(app, 2)                      # $44: still 80%, no repeat
    assert not app.warning and not app.error
    add(app, 10)                     # $54 -> crosses 100%
    assert "Transport budget: 100% reached." in app.error[0].value


def test_free_add_page_never_alerts(app):
    setup_user(app, "alerter7", spent=30)
    go(app, "Add transaction")
    add(app, 30)
    assert not app.warning and not app.error
