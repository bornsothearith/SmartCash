"""SCG-49 final analysis notebook: runs from the database top to bottom, every result explained."""
import contextlib
import io
import json
import os
from datetime import date, timedelta
from pathlib import Path

import matplotlib
import pandas as pd
import pytest

from smartcash import auth, config, db
from smartcash import final_analysis as fa
from smartcash import transactions as tx

matplotlib.use("Agg")
PW = "secret123"
NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "SCG49_final_analysis.ipynb"
START = date(2026, 9, 7)          # a Monday


def add(conn, uid, day, amount, category="Food & drinks", payment="Cash", tx_type="expense",
        change=0.0, change_currency=""):
    tx.add_transaction(conn, uid, tx.Transaction(day, tx_type, amount, "USD", category, payment,
                                                 "private note", change, change_currency))


def fill(conn):
    """Two real participants over 8 weeks, one demo user, one typing mistake."""
    a = auth.create_user(conn, "alice_secret", PW, PW)
    b = auth.create_user(conn, "bob_secret", PW, PW)
    for i in range(56):
        day = START + timedelta(days=i)
        add(conn, a, day, 2 + i % 3, "Food & drinks", "Cash")
        add(conn, b, day, 1 + i % 2, "Transport", "Mobile banking / QR")
    add(conn, a, START + timedelta(days=3), 300, "Food & drinks")       # 100x: typing mistake
    add(conn, a, START, 200, "Allowance", tx_type="income")
    demo = auth.create_user(conn, "demo_secret", PW, PW)
    tx.load_demo_data(conn, demo, n=20)
    return a, b


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "final.db")
    yield c
    c.close()


# ---------------- loading ----------------
def test_load_uses_real_rows_with_codes_not_names(conn):
    fill(conn)
    frame, used_demo = fa.load(conn)
    assert not used_demo and set(frame.is_demo) == {0}
    assert set(frame.participant) == {"P01", "P02"}
    assert "user_id" not in frame and "note" not in frame


def test_load_falls_back_to_demo_and_says_so(conn):
    demo = auth.create_user(conn, "only_demo", PW, PW)
    tx.load_demo_data(conn, demo, n=10)
    frame, used_demo = fa.load(conn)
    assert used_demo and len(frame)
    assert "must NOT be reported" in fa.explain_overview(fa.overview(frame), used_demo)


def test_load_subtracts_change_and_respects_as_of(conn):
    uid = auth.create_user(conn, "changer", PW, PW)
    add(conn, uid, START, 5, change=1, change_currency="USD")
    add(conn, uid, START + timedelta(days=10), 9)
    frame, _ = fa.load(conn, as_of=START + timedelta(days=5))
    assert list(frame.usd) == [4.0]


def test_empty_database(conn):
    frame, used_demo = fa.load(conn)
    assert frame.empty and not used_demo
    assert "no expenses" in fa.explain_overview(fa.overview(frame), used_demo)


# ---------------- results and their explanations ----------------
def test_explanations_match_the_numbers(conn):
    fill(conn)
    frame, used_demo = fa.load(conn)
    info = fa.overview(frame)
    assert (info["participants"], info["expenses"], info["income_rows"]) == (2, 113, 1)
    assert "113 expenses and 1 income records from 2 participant(s)" in fa.explain_overview(info, used_demo)

    from smartcash import outliers
    spend_all = fa.expenses(frame)
    flagged = outliers.flag(spend_all)
    spend = outliers.clean(spend_all, flagged)
    assert len(spend) == 112
    assert "1 were removed" in fa.explain_outliers(flagged, len(spend_all), len(spend))

    payments = fa.payment_split(spend).set_index("kind")
    assert payments.loc["Cash", "transactions"] == 56
    assert payments.share_percent.sum() == pytest.approx(100, abs=.2)
    assert "Cash" in fa.explain_payment(payments.reset_index())

    categories, participants = fa.descriptive(spend)
    assert "Food & drinks has the highest average expense ($2.98" in fa.explain_categories(categories)
    assert "across 2 participants" in fa.explain_participants(participants)

    check = fa.weekly_forecast_check(spend)
    assert len(check["checks"]) == 4                        # 8 full weeks, 4 can be checked
    assert check["mae"] < 1                                 # nearly the same every week
    assert "over 4 weeks" in fa.explain_forecast(check)


def test_monthly_totals(conn):
    fill(conn)
    frame, _ = fa.load(conn)
    monthly = fa.monthly_totals(frame).set_index("month")
    assert monthly.loc["2026-09", "income"] == 200
    assert monthly.spending.sum() == pytest.approx(fa.expenses(frame).usd.sum(), abs=.05)


def test_not_enough_weeks_for_forecast_check():
    spend = pd.DataFrame({"participant": ["P01"], "tx_date": [START], "usd": [2.0]})
    assert "Fewer than 5 weeks" in fa.explain_forecast(fa.weekly_forecast_check(spend))


# ---------------- the notebook itself ----------------
def run_notebook():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    out = io.StringIO()
    scope = {}
    with contextlib.redirect_stdout(out):
        for cell in nb["cells"]:
            if cell["cell_type"] == "code":
                exec(cell["source"].replace("plt.show()", "plt.close('all')"), scope)
    return nb, out.getvalue(), scope


def test_notebook_runs_top_to_bottom_from_the_database(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "nb.db")
    monkeypatch.setattr(config, "database_url", lambda: None)
    c = db.connect()
    fill(c)
    c.close()
    cwd = os.getcwd()
    try:
        nb, printed, scope = run_notebook()
    finally:
        os.chdir(cwd)
    assert "local SQLite file" in printed and "DEMO DATA" not in printed
    assert "2 participant(s)" in printed and "1 were removed" in printed
    for secret in ("alice_secret", "bob_secret", "demo_secret", "private note"):
        assert secret not in printed
    # every result section prints its written explanation
    explained = [s for s in nb["cells"] if s["cell_type"] == "code" and "fa.explain_" in s["source"]]
    assert len(explained) == 10
