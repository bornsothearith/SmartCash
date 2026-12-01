"""SCG-77 Premium monthly report: export with KPIs, categories and budget results (PDF/CSV)."""
import csv
import io
from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from smartcash import analytics, auth, budgets, config, db, reports
from smartcash import transactions as tx

PW = "secret123"
MONTH = "2026-11"
TODAY = date(2026, 12, 1)
LOCK = "class='sc-lock'"


def add(conn, uid, day, amount, category, tx_type="expense", currency="USD", change=0.0,
        change_currency=""):
    tx.add_transaction(conn, uid, tx.Transaction(day, tx_type, amount, currency, category, "Cash",
                                                 "", change, change_currency))


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "report.db")
    yield c
    c.close()


@pytest.fixture
def filled(conn):
    uid = auth.create_user(conn, "reporter1", PW, PW)
    add(conn, uid, date(2026, 11, 1), 200, "Allowance", tx_type="income")
    add(conn, uid, date(2026, 11, 3), 30, "Food & drinks")
    add(conn, uid, date(2026, 11, 9), 12, "Food & drinks", change=2, change_currency="USD")
    add(conn, uid, date(2026, 11, 20), 50, "Transport")
    add(conn, uid, date(2026, 10, 30), 99, "Transport")            # October: not in the report
    budgets.save_budget(conn, uid, MONTH, "Food & drinks", 30)       # 40 spent -> over
    budgets.save_budget(conn, uid, MONTH, "Transport", 80)           # 50 spent -> on track
    return uid


def test_report_has_kpis_categories_and_budgets(conn, filled):
    r = reports.monthly_report(conn, filled, MONTH, today=TODAY)
    assert r["title"] == "November 2026" and not r["partial"]
    assert r["kpis"] == {"income": 200.0, "spending": 90.0, "net": 110.0, "savings_rate": 55.0}
    assert r["transactions"] == 4
    assert [(c["category"], c["usd"], c["share_percent"]) for c in r["categories"]] == [
        ("Transport", 50.0, 55.6), ("Food & drinks", 40.0, 44.4)]
    by_cat = {b["category"]: b for b in r["budgets"]}
    assert (by_cat["Food & drinks"]["left_usd"], by_cat["Food & drinks"]["status"]) == (-10.0, "Over budget")
    assert (by_cat["Transport"]["used_percent"], by_cat["Transport"]["status"]) == (62, "On track")


def test_report_matches_the_dashboard_numbers(conn, filled):
    r = reports.monthly_report(conn, filled, MONTH, today=TODAY)
    dash = analytics.period_metrics(conn, filled, date(2026, 11, 1), date(2026, 11, 30))["current"]
    assert r["kpis"]["spending"] == pytest.approx(dash["spending"])
    assert sum(c["usd"] for c in r["categories"]) == pytest.approx(dash["spending"])


def test_summary_sentence(conn, filled):
    text = reports.summary_sentence(reports.monthly_report(conn, filled, MONTH, today=TODAY))
    assert text == ("In November 2026 you earned $200.00 and spent $90.00, so you saved $110.00 "
                    "(55.0% of income). The biggest category was Transport (55.6% of spending). "
                    "Over budget: Food & drinks.")


def test_this_month_is_partial_and_future_month_is_refused(conn, filled):
    r = reports.monthly_report(conn, filled, "2026-12", today=TODAY)
    assert r["partial"] and r["end"] == TODAY and r["transactions"] == 0
    assert reports.summary_sentence(r) == "No transactions recorded in December 2026."
    with pytest.raises(ValueError, match="hasn't started"):
        reports.monthly_report(conn, filled, "2027-01", today=TODAY)


def test_report_only_shows_own_data(conn, filled):
    other = auth.create_user(conn, "reporter2", PW, PW)
    r = reports.monthly_report(conn, other, MONTH, today=TODAY)
    assert r["transactions"] == 0 and r["categories"] == [] and r["budgets"] == []


def test_csv_export(conn, filled):
    data = reports.to_csv(reports.monthly_report(conn, filled, MONTH, today=TODAY))
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8"))))
    kpi = {r["item"]: r for r in rows if r["section"] == "KPI"}
    assert kpi["Income"]["usd"] == "200.00" and kpi["Savings rate"]["percent"] == "55.0"
    assert [r["item"] for r in rows if r["section"] == "Category"] == ["Transport", "Food & drinks"]
    food = next(r for r in rows if r["section"] == "Budget" and r["item"] == "Food & drinks")
    assert (food["limit_usd"], food["left_usd"], food["status"]) == ("30.00", "-10.00", "Over budget")


def test_pdf_export_is_one_page(conn, filled):
    pdf = reports.to_pdf(reports.monthly_report(conn, filled, MONTH, today=TODAY))
    assert pdf.startswith(b"%PDF") and len(pdf) > 3000
    assert pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") + pdf.count(b"/Type /Page>") == 1
    assert b"SmartCash report November 2026" in pdf                    # document title
    empty = reports.monthly_report(conn, filled, "2026-12", today=TODAY)
    assert reports.to_pdf(empty).startswith(b"%PDF")                   # empty month still works


def test_months_to_offer():
    assert reports.months_to_offer(date(2026, 2, 15), count=3) == ["2026-02", "2026-01", "2025-12"]


# ---------------- the app ----------------
@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    return AppTest.from_file("../app.py", default_timeout=30)


def open_reports(app, premium=True):
    c = db.connect()
    uid = auth.create_user(c, "reporter3", PW, PW)
    add(c, uid, date.today(), 25, "Transport")
    budgets.save_budget(c, uid, budgets.month_key(date.today()), "Transport", 20)
    app.session_state["user"] = {"id": uid, "username": "reporter3"}
    app.run()
    if premium:
        app.sidebar.toggle(key="premium_demo").set_value(True).run()
    app.sidebar.radio[0].set_value("Reports").run()
    assert not app.exception, app.exception


def test_free_plan_sees_a_lock(app):
    open_reports(app, premium=False)
    assert LOCK in " ".join(m.value for m in app.main.markdown)
    assert not app.get("download_button")


def test_premium_sees_report_and_two_downloads(app):
    open_reports(app)
    page = " ".join(m.value for m in app.main.markdown)
    assert "Over budget: Transport." in page and "\\$25.00" in page
    tables = [d.value for d in app.dataframe]
    assert any("Status" in t.columns and t.Status.iloc[0] == "Over budget" for t in tables)
    labels = [b.proto.label for b in app.get("download_button")]
    assert labels == ["Download PDF", "Download CSV"]
