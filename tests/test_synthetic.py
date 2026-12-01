"""Checks the acceptance criteria for SCG-29 Synthetic test data."""
import csv
from datetime import date

from smartcash import synthetic
from smartcash import transactions as tx


def test_normal_rows_are_valid_and_marked_fake():
    rows = synthetic.normal_rows(200)
    assert len(rows) == 200
    assert all(r["source"] == "synthetic" and r["problem"] == "" for r in rows)
    expenses = [r for r in rows if r["tx_type"] == "expense"]
    assert all(not tx.validate_expense(synthetic.to_expense(r)) for r in expenses)


def test_normal_rows_have_both_currencies_and_income():
    rows = synthetic.normal_rows(200)
    assert {r["currency"] for r in rows} == {"USD", "KHR"}
    income = [r for r in rows if r["tx_type"] == "income"]
    assert income and all(r["category"] in synthetic.INCOME_CATEGORIES for r in income)
    assert all(r["amount"] > 0 and r["tx_date"] <= date.today() for r in income)


def test_every_messy_kind_appears_and_is_rejected():
    rows = synthetic.messy_rows(40)
    kinds = {r["problem"] for r in rows}
    assert set(synthetic.MESSY_KINDS) | {"duplicate"} <= kinds
    for r in rows:
        if r["problem"] != "duplicate":
            assert tx.validate_expense(synthetic.to_expense(r)), r["problem"]


def test_duplicates_come_in_identical_pairs():
    dups = [r for r in synthetic.messy_rows(40) if r["problem"] == "duplicate"]
    assert dups and len(dups) % 2 == 0
    keys = [tuple(r.values()) for r in dups]
    assert all(keys.count(k) >= 2 for k in keys)


def test_same_seed_gives_same_data():
    assert synthetic.normal_rows(50, seed=3) == synthetic.normal_rows(50, seed=3)


def test_csv_round_trip(tmp_path):
    rows = synthetic.normal_rows(10) + synthetic.messy_rows(10)
    path = synthetic.write_csv(rows, tmp_path / "out.csv")
    with open(path, encoding="utf-8") as f:
        back = list(csv.DictReader(f))
    assert len(back) == len(rows)
    assert all(r["source"] == "synthetic" for r in back)


# ---------------- SCG-29: synthetic / demo data is never used for findings ----------------
def _findings_setup(tmp_path):
    from smartcash import auth, db
    conn = db.connect(tmp_path / "findings.db")
    real = auth.create_user(conn, "real_user", "secret123", "secret123")
    fake = auth.create_user(conn, "demo_user", "secret123", "secret123")
    return conn, real, fake


def test_demo_rows_are_left_out_of_study_findings(tmp_path):
    from smartcash import study_insights as study
    conn, real, fake = _findings_setup(tmp_path)
    tx.add_transaction(conn, real, tx.Transaction(date(2026, 11, 3), "expense", 7, "USD",
                                                  "Transport", "Cash", "real"))
    tx.reset_demo_data(conn, fake)          # "Add demo data" button: 60 expenses + 45 income
    tx.load_demo_data(conn, real, n=10)     # demo rows of a REAL user are left out too
    frame, people = study.group_expenses(conn)
    assert people == 1                       # only the real user counts
    assert frame.usd.tolist() == [7.0]       # only the one real expense


def test_imported_synthetic_file_is_left_out_of_study_findings(tmp_path):
    import io
    from smartcash import diary_import
    from smartcash import study_insights as study
    conn, real, _ = _findings_setup(tmp_path)
    rows = synthetic.normal_rows(20, seed=29, today=date(2026, 11, 18))
    path = synthetic.write_csv(rows, tmp_path / "synthetic.csv")   # every row: source=synthetic
    result = diary_import.import_csv(conn, real, io.BytesIO(path.read_bytes()))
    assert result["imported"] > 0
    assert all(r["is_demo"] == 1 for r in tx.filter_transactions(conn, real))
    frame, people = study.group_expenses(conn)
    assert frame.empty and people == 0


def test_study_page_with_only_demo_data_shows_no_findings(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from smartcash import auth, config, db
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    monkeypatch.setenv("SMARTCASH_SHOW_STUDY_INSIGHTS", "1")   # page is hidden by default
    conn = db.connect()
    uid = auth.create_user(conn, "demo_only", "secret123", "secret123")
    tx.reset_demo_data(conn, uid)
    app = AppTest.from_file("../app.py", default_timeout=30)
    app.session_state["user"] = {"id": uid, "username": "demo_only"}
    app.session_state["page"] = "Study Insights"
    app.run()
    assert not app.exception
    assert any("No real spending" in i.value for i in app.info)
    assert not app.get("vega_lite_chart")                       # no charts built from fake data
