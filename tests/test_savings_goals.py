"""SCG-76 Premium savings goals: goal, target date and progress; feasibility estimate."""
from datetime import date, timedelta

import pytest
from streamlit.testing.v1 import AppTest

from smartcash import auth, config, db, goals
from smartcash import transactions as tx

PW = "secret123"
TODAY = date(2026, 12, 1)
LOCK = "class='sc-lock'"


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "goals.db")
    yield c
    c.close()


@pytest.fixture
def uid(conn):
    return auth.create_user(conn, "saver1", PW, PW)


def money(conn, uid, day, amount, tx_type):
    category = "Allowance" if tx_type == "income" else "Food & drinks"
    tx.add_transaction(conn, uid, tx.Transaction(day, tx_type, amount, "USD", category, "Cash"))


def goal(target=300.0, saved=0.0, months=6):
    return {"id": 1, "name": "Laptop", "target_usd": target, "saved_usd": saved,
            "target_date": TODAY + timedelta(days=round(months * goals.DAYS_PER_MONTH))}


# ---------------- saving goals ----------------
def test_create_list_add_and_delete(conn, uid):
    gid = goals.create_goal(conn, uid, "  New laptop ", 300, TODAY + timedelta(days=90), 20,
                            today=TODAY)
    [g] = goals.list_goals(conn, uid)
    assert (g["name"], g["target_usd"], g["saved_usd"]) == ("New laptop", 300.0, 20.0)
    assert g["target_date"] == TODAY + timedelta(days=90)
    goals.add_saving(conn, uid, gid, 30)
    goals.add_saving(conn, uid, gid, -10)                   # take some back out
    assert goals.list_goals(conn, uid)[0]["saved_usd"] == 40.0
    goals.delete_goal(conn, uid, gid)
    assert goals.list_goals(conn, uid) == []


@pytest.mark.parametrize("args,message", [
    (("", 100, 30), "name"),
    (("x" * 61, 100, 30), "60 characters"),
    (("Bike", 0, 30), "more than \\$0"),
    (("Bike", 100, 0), "future"),
    (("Bike", 100, -5), "future"),
])
def test_bad_goals_are_refused(conn, uid, args, message):
    name, target, days = args
    with pytest.raises(ValueError, match=message):
        goals.create_goal(conn, uid, name, target, TODAY + timedelta(days=days), today=TODAY)


def test_cannot_take_out_more_than_saved_or_touch_others(conn, uid):
    gid = goals.create_goal(conn, uid, "Bike", 100, TODAY + timedelta(days=30), 5, today=TODAY)
    with pytest.raises(ValueError, match="at most"):
        goals.add_saving(conn, uid, gid, -6)
    other = auth.create_user(conn, "saver2", PW, PW)
    with pytest.raises(ValueError, match="doesn't exist"):
        goals.add_saving(conn, other, gid, 10)
    goals.delete_goal(conn, other, gid)                     # not theirs: nothing happens
    assert goals.list_goals(conn, other) == [] and len(goals.list_goals(conn, uid)) == 1


# ---------------- feasibility ----------------
def test_average_monthly_saving_from_last_full_months(conn, uid):
    money(conn, uid, date(2026, 9, 5), 200, "income")
    money(conn, uid, date(2026, 9, 9), 150, "expense")      # September: +50
    money(conn, uid, date(2026, 10, 5), 200, "income")
    money(conn, uid, date(2026, 10, 9), 100, "expense")     # October: +100
    money(conn, uid, date(2026, 11, 9), 30, "expense")      # November: -30
    money(conn, uid, date(2026, 12, 1), 999, "income")      # this month: not full, ignored
    assert goals.average_monthly_saving(conn, uid, today=TODAY) == (40.0, 3)


def test_average_counts_only_from_first_month_with_data(conn, uid):
    money(conn, uid, date(2026, 11, 5), 120, "income")
    assert goals.average_monthly_saving(conn, uid, today=TODAY) == (120.0, 1)


def test_no_history(conn, uid):
    assert goals.average_monthly_saving(conn, uid, today=TODAY) == (None, 0)
    check = goals.feasibility(goal(), None, today=TODAY)
    assert check["status"] == goals.NO_HISTORY and "full month" in check["message"]


def test_on_track_tight_and_unlikely():
    on = goals.feasibility(goal(300, 0, months=6), 60, today=TODAY)       # needs 50 a month
    assert on["status"] == goals.ON_TRACK and on["needed_per_month"] == pytest.approx(50, abs=.2)
    assert on["percent"] == 0 and on["left"] == 300
    tight = goals.feasibility(goal(300, 0, months=6), 30, today=TODAY)
    assert tight["status"] == goals.TIGHT and "Save $19.90 more a month, or move the date later" in tight["message"]
    unlikely = goals.feasibility(goal(300, 0, months=6), 10, today=TODAY)
    assert unlikely["status"] == goals.UNLIKELY and "about 30 months" in unlikely["message"]
    losing = goals.feasibility(goal(300, 0, months=6), -15, today=TODAY)
    assert losing["status"] == goals.UNLIKELY and "spent more than you earned" in losing["message"]


def test_progress_reached_and_date_passed():
    half = goals.feasibility(goal(300, 150), 100, today=TODAY)
    assert half["percent"] == 50 and half["left"] == 150
    assert half["needed_per_month"] == pytest.approx(25, abs=.1)
    done = goals.feasibility(goal(300, 320), 0, today=TODAY)
    assert done["status"] == goals.REACHED and done["percent"] == 100
    late = goals.feasibility(goal(300, 100, months=-1), 100, today=TODAY)
    assert late["status"] == goals.PASSED and "$200.00 still to save" in late["message"]


def test_less_than_a_month_left_needs_everything_now():
    soon = goals.feasibility(goal(100, 40, months=0.3), 100, today=TODAY)
    assert soon["needed_per_month"] == 60.0 and soon["status"] == goals.ON_TRACK


# ---------------- the app ----------------
@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    return AppTest.from_file("../app.py", default_timeout=30)


def open_goals(app, premium=True):
    c = db.connect()
    uid = auth.create_user(c, "saver3", PW, PW)
    app.session_state["user"] = {"id": uid, "username": "saver3"}
    app.run()
    if premium:
        app.sidebar.toggle(key="premium_demo").set_value(True).run()
    app.sidebar.radio[0].set_value("Goals").run()
    assert not app.exception, app.exception
    return c, uid


def test_free_plan_sees_a_lock(app):
    open_goals(app, premium=False)
    assert LOCK in " ".join(m.value for m in app.main.markdown)
    assert not app.button or all(b.label != "Save goal" for b in app.button)


def test_premium_adds_a_goal_and_puts_money_aside(app):
    c, uid = open_goals(app)
    app.text_input[0].input("New laptop")
    next(n for n in app.number_input if n.label == "Target (USD)").set_value(300.0)
    next(b for b in app.button if b.label == "Save goal").click().run()
    assert not app.exception, app.exception
    assert any("Goal saved: New laptop." in s.value for s in app.success)
    page = " ".join(m.value for m in app.main.markdown)
    assert "New laptop" in page and "\\$0.00 of \\$300.00 (0%)" in page
    assert any("Not enough history" in i.value for i in app.info)     # feasibility shown
    app.number_input(key=f"goal-amount-{goals.list_goals(c, uid)[0]['id']}").set_value(75.0)
    next(b for b in app.button if b.label == "Add").click().run()
    assert goals.list_goals(c, uid)[0]["saved_usd"] == 75.0
    assert "\\$75.00 of \\$300.00 (25%)" in " ".join(m.value for m in app.main.markdown)
    next(b for b in app.button if b.label == "Delete").click().run()
    assert goals.list_goals(c, uid) == []
