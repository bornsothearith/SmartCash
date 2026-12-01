"""SCG-159 Leave the study and delete my data."""
import csv
import io
import json
import os
from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from smartcash import auth, budgets, config, consent, db, diary_import, my_data, user_settings
from smartcash import transactions as tx
from smartcash import transfers as trf

PW = "secret123"
TODAY = date(2026, 12, 1)
PG_URL = os.environ.get("SMARTCASH_TEST_PG_URL")
FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "diary_standard.csv")


@pytest.fixture(params=["sqlite", "postgres"])
def conn(request, tmp_path):
    if request.param == "sqlite":
        c = db.connect(tmp_path / "leave.db")
    else:
        if not PG_URL:
            pytest.skip("set SMARTCASH_TEST_PG_URL to also check PostgreSQL")
        import psycopg
        from smartcash.database import connection
        with psycopg.connect(PG_URL, autocommit=True) as pg:
            pg.execute("DROP SCHEMA public CASCADE")
            pg.execute("CREATE SCHEMA public")
        connection._pg_ready.clear()
        c = connection.connect_postgres(PG_URL)
    yield c
    c.close()


def fill_everything(c, uid):
    """Put rows for this user in EVERY data table."""
    tx.reset_demo_data(c, uid, today=TODAY)                         # transactions + transfers
    tx.add_transaction(c, uid, tx.Transaction(TODAY, "expense", 3, "USD", "Transport", "Cash", "mine"))
    with open(FIXTURE, "rb") as f:
        diary_import.import_csv(c, uid, io.BytesIO(f.read()))       # diary_raw + import keys
    consent.grant(c, uid)                                           # diary_consents
    budgets.save_budget(c, uid, "2026-12", "Transport", 40)         # budgets
    from smartcash import goals
    goals.create_goal(c, uid, "New laptop", 500, date(2027, 6, 1), today=TODAY)  # savings_goals
    user_settings.save(c, uid, "KHR", ["Transport"])                # user_settings
    from smartcash import recurring
    recurring.add_rule(c, uid, recurring.Rule(                      # recurring_rules + runs
        tx.Transaction(date(2026, 11, 1), "expense", 50, "USD", "Rent & utilities", "Cash",
                       "rent"), "monthly"))
    recurring.run_due(c, uid, today=TODAY)


def test_every_table_is_filled_by_the_test(conn):
    uid = auth.create_user(conn, "leaver", PW, PW)
    fill_everything(conn, uid)
    rows = my_data.remaining_rows(conn, uid)
    assert set(rows) == set(my_data.DATA_TABLES) | {"users"}
    assert all(n > 0 for n in rows.values()), rows                  # the test really covers all


def test_delete_removes_every_row_and_only_this_user(conn):
    uid = auth.create_user(conn, "leaver", PW, PW)
    keep = auth.create_user(conn, "stayer", PW, PW)
    fill_everything(conn, uid)
    fill_everything(conn, keep)
    before_other = my_data.remaining_rows(conn, keep)

    reference = my_data.delete_everything(conn, uid)

    assert all(n == 0 for n in my_data.remaining_rows(conn, uid).values())   # SQL check: 0 left
    assert my_data.remaining_rows(conn, keep) == before_other               # others untouched
    with pytest.raises(auth.LoginError):
        auth.login(conn, "leaver", PW)                                       # account gone
    # analytics (summary views) are empty for the user
    assert conn.execute("SELECT COUNT(*) AS n FROM monthly_totals WHERE user_id = ?",
                        (uid,)).fetchone()["n"] == 0


def test_deletion_is_logged_anonymously(conn):
    uid = auth.create_user(conn, "leaver_named", PW, PW)
    fill_everything(conn, uid)
    reference = my_data.delete_everything(conn, uid)
    entry = my_data.log_entry(conn, reference)
    assert reference.startswith("DEL-") and entry["verified_zero"] == 1
    assert entry["deleted_at"].startswith(str(date.today().year))
    counts = json.loads(entry["rows_deleted"])
    assert counts["transactions"] > 0 and counts["users"] == 1
    text = json.dumps(entry)
    assert "leaver_named" not in text and f'"user_id": {uid}' not in text      # anonymous
    assert "user_id" not in entry


def test_export_before_delete_has_all_records(conn):
    uid = auth.create_user(conn, "exporter", PW, PW)
    fill_everything(conn, uid)
    rows = list(csv.DictReader(io.StringIO(my_data.export_csv(conn, uid).decode("utf-8-sig"))))
    assert sum(r["record"] == "transaction" for r in rows) == len(tx.filter_transactions(conn, uid))
    assert sum(r["record"] == "transfer" for r in rows) == len(trf.list_transfers(conn, uid))
    assert any(r["note"] == "mine" for r in rows)


# ---------------- in the app ----------------
@pytest.fixture
def app_user(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    c = db.connect()
    uid = auth.create_user(c, "app_leaver", PW, PW)
    user_settings.skip(c, uid)
    app = AppTest.from_file("../app.py", default_timeout=60)
    app.session_state["user"] = {"id": uid, "username": "app_leaver"}
    app.session_state["page"] = "Import diary"
    return app, c, uid


@pytest.mark.parametrize("with_consent", [False, True])
def test_leave_and_delete_in_the_app(app_user, with_consent):
    app, c, uid = app_user
    tx.reset_demo_data(c, uid, today=TODAY)
    if with_consent:
        consent.grant(c, uid)
    app.run()
    assert not app.exception, app.exception
    delete = next(b for b in app.button if b.label == "3. Delete all my data")
    assert delete.disabled                                          # must confirm first
    assert any(d.label == "1. Download my data (CSV)" for d in app.get("download_button"))
    next(cb for cb in app.checkbox if cb.label.startswith("2. I understand")).check().run()
    next(b for b in app.button if b.label == "3. Delete all my data").click().run()
    assert not app.exception, app.exception
    assert app.title[0].value == "Welcome to SmartCash"             # logged out
    assert any("Your deletion reference is" in s.value for s in app.success)
    assert all(n == 0 for n in my_data.remaining_rows(db.connect(), uid).values())


def test_delete_warning_names_every_kind_of_data(app_user):
    """The warning must name what is deleted, including recurring entries (SCG-79)."""
    app, c, uid = app_user
    app.run()
    text = " ".join(m.value for m in app.markdown)
    for word in ["transactions", "transfers", "recurring entries", "imports", "budgets",
                 "goals", "settings", "study permission"]:
        assert word in text, word
