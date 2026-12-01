"""SCG-160 Transfers between your own accounts: listed, but never income or spending."""
import os
from datetime import date, timedelta

import pytest
from streamlit.testing.v1 import AppTest

from smartcash import analytics, auth, config, db, summaries
from smartcash import transactions as tx
from smartcash import transfers as trf
from smartcash.ui import charts

PW = "secret123"
TODAY = date(2026, 12, 1)
PG_URL = os.environ.get("SMARTCASH_TEST_PG_URL")
ATM = trf.Transfer(date(2026, 11, 20), 20, "USD", "Mobile banking / QR", "Cash", "ATM")


@pytest.fixture(params=["sqlite", "postgres"])
def conn_uid(request, tmp_path):
    if request.param == "sqlite":
        conn = db.connect(tmp_path / "transfers.db")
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
    uid = auth.create_user(conn, "mover", PW, PW)
    yield conn, uid
    conn.close()


def everything_on_the_dashboard(conn, uid, start, end):
    rows = tx.filter_transactions(conn, uid, start, end)
    for r in rows:
        r["usd"] = tx.spent_usd(r)
    return {
        "kpis": analytics.period_metrics(conn, uid, start, end)["current"],
        "categories": charts.category_totals(rows).to_dict("records"),
        "trend": charts.spending_trend(rows, start, end).usd.tolist(),
        "rows": len(rows),
        "monthly": summaries.monthly(conn, uid) if hasattr(summaries, "monthly") else None,
    }


# ---------------- the transfer type ----------------
def test_transfer_is_saved_and_listed(conn_uid):
    conn, uid = conn_uid
    tid = trf.add_transfer(conn, uid, ATM)
    saved = trf.list_transfers(conn, uid)
    assert [r["id"] for r in saved] == [tid]
    assert (saved[0]["amount"], saved[0]["currency"]) == (20, "USD")
    assert trf.label(saved[0]) == "Mobile banking / QR → Cash"


@pytest.mark.parametrize("change, message", [
    (dict(amount=0), "more than 0"),
    (dict(currency="EUR"), "USD or KHR"),
    (dict(currency="KHR", amount=2500.5), "whole numbers"),
    (dict(to_account="Mobile banking / QR"), "different accounts"),
    (dict(from_account="Piggy bank"), "from the list"),
    (dict(tx_date=date.today() + timedelta(days=1)), "future"),
])
def test_bad_transfers_are_rejected(conn_uid, change, message):
    conn, uid = conn_uid
    bad = trf.Transfer(**{**ATM.__dict__, **change})
    assert any(message in p for p in trf.validate_transfer(bad))
    with pytest.raises(ValueError):
        trf.add_transfer(conn, uid, bad)
    assert trf.list_transfers(conn, uid) == []


# ---------------- AC: totals and charts are unchanged ----------------
def test_totals_and_charts_unchanged_after_transfers(conn_uid):
    conn, uid = conn_uid
    tx.reset_demo_data(conn, uid, today=TODAY)
    for start, end in [(TODAY - timedelta(days=29), TODAY), (date(2026, 11, 1), date(2026, 11, 30))]:
        before = everything_on_the_dashboard(conn, uid, start, end)
        trf.add_transfer(conn, uid, trf.Transfer(start + timedelta(days=3), 50, "USD",
                                                 "Mobile banking / QR", "Cash"))
        trf.add_transfer(conn, uid, trf.Transfer(start + timedelta(days=5), 80000, "KHR",
                                                 "Cash", "Card"))
        assert everything_on_the_dashboard(conn, uid, start, end) == before


def test_transfers_are_per_user_and_deletable(conn_uid):
    conn, uid = conn_uid
    other = auth.create_user(conn, "other_mover", PW, PW)
    tid = trf.add_transfer(conn, uid, ATM)
    assert trf.list_transfers(conn, other) == []
    with pytest.raises(ValueError):
        trf.delete_transfer(conn, other, tid)          # not yours
    trf.delete_transfer(conn, uid, tid)
    assert trf.list_transfers(conn, uid) == []


def test_demo_has_transfers_and_remove_clears_them(conn_uid):
    conn, uid = conn_uid
    added = tx.reset_demo_data(conn, uid, today=TODAY)
    assert added["transfers"] >= 5
    assert all(r["note"].startswith("Demo:") for r in trf.list_transfers(conn, uid))
    trf.add_transfer(conn, uid, ATM)                    # a real one must survive
    tx.clear_demo_data(conn, uid)
    assert [r["note"] for r in trf.list_transfers(conn, uid)] == ["ATM"]


# ---------------- in the app ----------------
@pytest.fixture
def app_user(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    conn = db.connect()
    uid = auth.create_user(conn, "app_mover", PW, PW)
    app = AppTest.from_file("../app.py", default_timeout=60)
    app.session_state["user"] = {"id": uid, "username": "app_mover"}
    return app, conn, uid


def test_add_transfer_in_the_app(app_user):
    app, conn, uid = app_user
    app.session_state["page"] = "Add transaction"
    app.run()
    next(r for r in app.radio if r.label == "Transaction type").set_value("transfer").run()
    assert not app.exception, app.exception
    app.number_input[0].set_value(20)
    next(b for b in app.button if b.label == "Save transfer").click().run()
    assert not app.exception, app.exception
    assert any("Not counted as spending" in s.value for s in app.success)
    assert len(trf.list_transfers(conn, uid)) == 1
    assert tx.filter_transactions(conn, uid) == []         # nothing added as income/spending


def test_transfer_listed_with_own_label_and_cards_unchanged(app_user):
    app, conn, uid = app_user
    tx.add_transaction(conn, uid, tx.Transaction(date.today(), "expense", 3, "USD",
                                                 "Food & drinks", "Cash"))
    trf.add_transfer(conn, uid, trf.Transfer(date.today(), 20, "USD", "Mobile banking / QR", "Cash"))
    app.session_state["page"] = "Transactions"
    app.run()
    assert not app.exception, app.exception
    html = " ".join(m.value for m in app.markdown)
    assert "⇄ Transfer" in html and "Mobile banking / QR → Cash" in html     # own label
    assert "$3.00" in html                                                      # spending card
    assert "$23.00" not in html                                                 # not $3 + $20
    assert any("not counted as income or spending" in c.value for c in app.caption)
    next(b for b in app.button if b.label == "Delete transfer").click().run()
    assert not app.exception and trf.list_transfers(conn, uid) == []


def test_type_filter_can_show_only_transfers(app_user):
    app, conn, uid = app_user
    tx.add_transaction(conn, uid, tx.Transaction(date.today(), "expense", 3, "USD",
                                                 "Food & drinks", "Cash"))
    trf.add_transfer(conn, uid, ATM.__class__(date.today(), 20, "USD", "Mobile banking / QR", "Cash"))
    app.session_state["page"] = "Transactions"
    app.run()
    next(m for m in app.multiselect if m.label == "Type").set_value(["transfer"]).run()
    assert not app.exception, app.exception
    html = " ".join(m.value for m in app.markdown)
    assert "Transfer" in html and "Food &amp; drinks" not in html
