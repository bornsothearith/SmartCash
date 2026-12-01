"""SCG-158 First-time setup: 3 steps, skippable, choices saved and used as defaults."""
from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from smartcash import auth, config, db, user_settings
from smartcash import transactions as tx

PW = "secret123"


@pytest.fixture
def app_user(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "setup.db")
    conn = db.connect()
    uid = auth.create_user(conn, "newbie", PW, PW)
    app = AppTest.from_file("../app.py", default_timeout=60)
    app.session_state["user"] = {"id": uid, "username": "newbie"}
    return app, conn, uid


def click(app, label):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception, app.exception


def setup_heading(app):
    return next((h.value for h in app.subheader if h.value.startswith("Welcome! Quick setup")), None)


# ---------------- SCG-270: 3 steps ----------------
def test_new_user_sees_3_step_setup_and_finishes_it(app_user):
    app, conn, uid = app_user
    app.run()
    assert setup_heading(app) == "Welcome! Quick setup · step 1 of 3"
    next(r for r in app.radio if r.label == "Your main currency").set_value("KHR")
    click(app, "Next →")
    assert setup_heading(app).endswith("step 2 of 3")
    next(m for m in app.multiselect if m.label == "Your favourite categories") \
        .set_value(["Transport", "Food & drinks"])
    click(app, "Next →")
    assert setup_heading(app).endswith("step 3 of 3")
    assert "How SmartCash works" in " ".join(m.value for m in app.markdown)
    click(app, "Finish setup")
    assert setup_heading(app) is None                         # done: not shown again
    assert user_settings.defaults(conn, uid) == {"currency": "KHR",
                                                 "categories": ["Transport", "Food & drinks"]}


def test_back_button_keeps_earlier_choice(app_user):
    app, _, _ = app_user
    app.run()
    next(r for r in app.radio if r.label == "Your main currency").set_value("KHR")
    click(app, "Next →")
    click(app, "← Back")
    assert next(r for r in app.radio if r.label == "Your main currency").value == "KHR"


# ---------------- SCG-271: skippable ----------------
@pytest.mark.parametrize("steps_before_skip", [0, 1, 2])
def test_setup_can_be_skipped_at_any_step(app_user, steps_before_skip):
    app, conn, uid = app_user
    app.run()
    for _ in range(steps_before_skip):
        click(app, "Next →")
    click(app, "Skip setup")
    assert setup_heading(app) is None
    assert not user_settings.needs_setup(conn, uid)
    assert user_settings.defaults(conn, uid) == {"currency": "USD", "categories": []}


def test_setup_is_not_shown_again_after_logging_in_again(app_user, tmp_path):
    app, conn, uid = app_user
    user_settings.skip(conn, uid)
    fresh = AppTest.from_file("../app.py", default_timeout=60)
    fresh.session_state["user"] = {"id": uid, "username": "newbie"}
    fresh.run()
    assert setup_heading(fresh) is None


# ---------------- SCG-272: saved and used as defaults ----------------
def test_add_form_uses_saved_defaults(app_user):
    app, conn, uid = app_user
    user_settings.save(conn, uid, "KHR", ["Transport", "Groceries"])
    app.session_state["page"] = "Add transaction"
    app.run()
    assert next(r for r in app.radio if r.label == "Currency").value == "KHR"
    category = next(s for s in app.selectbox if s.label == "Category")
    assert category.options[:2] == ["Transport", "Groceries"]     # favourites first
    assert category.value == "Transport"
    assert len(category.options) == len(tx.EXPENSE_CATEGORIES)    # nothing hidden


def test_settings_are_per_user(app_user):
    _, conn, uid = app_user
    other = auth.create_user(conn, "otherbie", PW, PW)
    user_settings.save(conn, uid, "KHR", ["Health"])
    assert user_settings.defaults(conn, other) == {"currency": "USD", "categories": []}
    assert user_settings.needs_setup(conn, other)


def test_bad_currency_is_refused(app_user):
    _, conn, uid = app_user
    with pytest.raises(ValueError):
        user_settings.save(conn, uid, "EUR", [])


# ---------------- story AC: empty dashboard shows a hint ----------------
def test_empty_dashboard_shows_first_transaction_hint(app_user):
    app, conn, uid = app_user
    user_settings.skip(conn, uid)
    app.session_state["page"] = "Overview"
    app.run()
    assert any("Add your first transaction" in i.value for i in app.info)
    click(app, "+ Add your first transaction")
    assert app.title[0].value == "Add transaction"


def test_hint_disappears_once_there_is_data(app_user):
    app, conn, uid = app_user
    user_settings.skip(conn, uid)
    tx.add_transaction(conn, uid, tx.Transaction(date.today(), "expense", 2, "USD",
                                                 "Transport", "Cash"))
    app.session_state["page"] = "Overview"
    app.run()
    assert not any("Add your first transaction" in i.value for i in app.info)
