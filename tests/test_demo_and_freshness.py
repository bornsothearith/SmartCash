"""Demo data contents and the 'fresh code after a push' guard."""
from datetime import date, timedelta

import pytest

from smartcash import auth, db, freshness
from smartcash import transactions as tx

PW = "secret123"
TODAY = date(2026, 11, 18)


@pytest.fixture
def conn_uid(tmp_path):
    c = db.connect(tmp_path / "demo.db")
    return c, auth.create_user(c, "demo_user", PW, PW)


# ---------------- demo data (presentation: 3 months of realistic, fake data) ----------------
def test_demo_has_enough_income_and_spending(conn_uid):
    c, uid = conn_uid
    added = tx.reset_demo_data(c, uid, today=TODAY)
    rows = tx.filter_transactions(c, uid)
    assert added["income"] >= 40 and added["expenses"] >= 30
    assert len(rows) == added["income"] + added["expenses"]
    assert all(r["is_demo"] == 1 and r["note"].startswith("Demo:") for r in rows)


def test_demo_is_valid_realistic_and_inside_3_months():
    rows = tx.presentation_demo_rows(TODAY)
    assert all(not tx.validate_transaction(t, today=TODAY) for t in rows)     # every row valid
    days = [t.tx_date for t in rows]
    assert min(days) == TODAY - timedelta(days=tx.DEMO_MONTHS_DAYS - 1) and max(days) <= TODAY
    spent = {t.category for t in rows if t.tx_type == "expense"}
    earned = {t.category for t in rows if t.tx_type == "income"}
    assert {"Food & drinks", "Transport", "Groceries", "Rent & utilities"} <= spent
    assert len(spent) >= 8                                                    # rich category chart
    assert earned == {"Allowance", "Part-time job", "Scholarship", "Gift"}
    assert {t.currency for t in rows} == {"USD", "KHR"}
    assert all(t.amount % 500 == 0 for t in rows if t.currency == "KHR")      # real riel prices
    assert any(t.change_amount for t in rows)                                 # "pay $, get riel back"
    food = sum(t.category == "Food & drinks" for t in rows)
    rent = sum(t.category == "Rent & utilities" for t in rows)
    assert food > 10 * rent                                                   # food is everyday, rent monthly


def test_demo_month_looks_like_a_student(conn_uid):
    """Last 30 days: income and spending in a believable range, small positive savings."""
    from smartcash import analytics
    c, uid = conn_uid
    tx.reset_demo_data(c, uid, today=TODAY)
    m = analytics.period_metrics(c, uid, TODAY - timedelta(days=29), TODAY)["current"]
    assert 150 <= m["spending"] <= 500 and 150 <= m["income"] <= 600
    assert 0 < m["savings_rate"] < 40


def test_demo_data_is_the_same_every_time():
    a = [(t.tx_date, t.amount, t.category) for t in tx.presentation_demo_rows(TODAY)]
    b = [(t.tx_date, t.amount, t.category) for t in tx.presentation_demo_rows(TODAY)]
    assert a == b


def test_remove_demo_keeps_real_rows(conn_uid):
    c, uid = conn_uid
    tx.add_transaction(c, uid, tx.Transaction(TODAY, "income", 5, "USD", "Gift", "Cash", "real"))
    tx.reset_demo_data(c, uid, today=TODAY)
    assert tx.has_demo_data(c, uid)
    tx.clear_demo_data(c, uid)
    assert [r["note"] for r in tx.filter_transactions(c, uid)] == ["real"]
    assert not tx.has_demo_data(c, uid)


# ---------------- fresh code after a push ----------------
def test_reload_only_when_files_changed(monkeypatch):
    monkeypatch.setattr(freshness, "_loaded_stamp", None)
    reloaded = []
    stamp = [100]
    run = lambda: freshness.reload_if_changed(lambda: stamp[0], lambda m: reloaded.append(m.__name__))
    assert run() is False and reloaded == []          # first run: just remember
    assert run() is False and reloaded == []          # nothing changed
    stamp[0] = 200                                    # a file changed (git push)
    assert run() is True
    assert "smartcash.transactions" in reloaded
    # modules are reloaded after the modules they import
    assert reloaded.index("smartcash.config") < reloaded.index("smartcash.rates") \
        < reloaded.index("smartcash.transactions") < reloaded.index("smartcash.diary_import")
    assert reloaded.index("smartcash.validation") < reloaded.index("smartcash.transactions")
    assert reloaded.index("smartcash.ui.theme") < reloaded.index("smartcash.ui.charts")
    reloaded.clear()
    assert run() is False and reloaded == []          # same stamp again: no extra reload


def test_reload_order_lists_every_module():
    """If someone adds a new smartcash module, they must add it to RELOAD_ORDER too."""
    root = freshness.PACKAGE_DIR
    found = set()
    for p in root.rglob("*.py"):
        parts = p.relative_to(root.parent).with_suffix("").parts
        name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        found.add(name)
    found -= {"smartcash", "smartcash.freshness"}
    assert found == set(freshness.RELOAD_ORDER), found ^ set(freshness.RELOAD_ORDER)
