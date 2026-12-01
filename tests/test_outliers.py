"""SCG-44 outlier analysis: IQR rule per category; each outlier kept or removed with a reason."""
from datetime import date, timedelta

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from smartcash import auth, config, db, descriptive_stats, outliers, synthetic
from smartcash import transactions as tx

PW = "secret123"
NORMAL_FOOD = [1.0, 1.5, 2.0, 2.0, 2.5, 2.5, 3.0, 3.0, 3.5, 4.0]     # median 2.5, IQR 1.0


def frame(food=(), rent=()):
    rows = [{"category": "Food & drinks", "usd": v} for v in NORMAL_FOOD + list(food)]
    rows += [{"category": "Rent & utilities", "usd": v} for v in rent]
    return pd.DataFrame(rows)


def test_normal_data_has_no_outliers():
    assert outliers.flag(frame()).empty


def test_iqr_fences_and_z_score():
    [row] = outliers.flag(frame(food=[9.0])).to_dict("records")
    q1, q3 = pd.Series(NORMAL_FOOD + [9.0]).quantile([.25, .75])
    assert row["high_fence"] == pytest.approx(q3 + 1.5 * (q3 - q1), abs=.01)
    assert row["direction"] == "high" and row["z_score"] == pytest.approx(2.89, abs=.01)


def test_unusual_but_possible_is_kept_with_reason():
    [row] = outliers.flag(frame(food=[9.0])).to_dict("records")
    assert row["decision"] == outliers.KEEP
    assert "unusual but possible" in row["reason"] and "median $2.50" in row["reason"]


def test_typing_mistake_is_removed_with_reason():
    [row] = outliers.flag(frame(food=[250.0])).to_dict("records")     # 100x the median
    assert row["decision"] == outliers.REMOVE
    assert "typing mistake" in row["reason"] and "100x" in row["reason"]


def test_big_payment_in_lumpy_category_is_kept():
    rent = [5, 6, 6, 7, 7, 8, 8, 9, 300]                             # monthly rent among bills
    [row] = outliers.flag(frame(rent=rent)).to_dict("records")
    assert row["category"] == "Rent & utilities" and row["decision"] == outliers.KEEP
    assert "one-off payments are normal" in row["reason"]


def test_low_outlier_is_kept():
    data = pd.DataFrame({"category": "Transport", "usd": [5, 5, 5.5, 6, 6, 6, 6.5, 7, 0.05]})
    [row] = outliers.flag(data).to_dict("records")
    assert (row["direction"], row["decision"]) == ("low", outliers.KEEP)


def test_small_categories_are_not_checked():
    small = pd.DataFrame({"category": "Health", "usd": [1, 1, 1, 500]})  # fewer than MIN_ROWS
    assert outliers.flag(small).empty


def test_clean_drops_only_removed_rows_and_summary_has_counts_only():
    data = frame(food=[9.0, 250.0])
    flagged = outliers.flag(data)
    cleaned = outliers.clean(data, flagged)
    assert len(cleaned) == len(data) - 1 and 250.0 not in set(cleaned.usd)
    assert 9.0 in set(cleaned.usd)
    table = outliers.summary(flagged)
    assert list(table.columns) == ["category", "direction", "decision", "expenses"]
    assert table.expenses.sum() == 2


def test_works_on_synthetic_study_data():
    rows = synthetic.normal_rows(200, seed=43)
    data = descriptive_stats.prepare_synthetic(rows, participants=8)
    data.loc[len(data)] = {**data.iloc[0].to_dict(), "category": "Food & drinks", "usd": 400.0}
    flagged = outliers.flag(data)
    assert set(flagged.decision) <= {outliers.KEEP, outliers.REMOVE}
    assert flagged.reason.str.len().min() > 0                       # every outlier has a reason
    assert 400.0 not in set(outliers.clean(data, flagged).usd)


# ---------------- Study Insights page ----------------
@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    monkeypatch.setenv("SMARTCASH_SHOW_STUDY_INSIGHTS", "1")   # page is hidden by default
    return AppTest.from_file("../app.py", default_timeout=30)


def test_study_page_leaves_out_typing_mistake_and_explains(app):
    c = db.connect()
    uid = auth.create_user(c, "outlier1", PW, PW)
    day = date.today() - timedelta(days=3)
    for amount in NORMAL_FOOD + [250.0]:
        tx.add_transaction(c, uid, tx.Transaction(day, "expense", amount, "USD",
                                                  "Food & drinks", "Cash"))
    app.session_state["user"] = {"id": uid, "username": "outlier1"}
    app.run()
    app.sidebar.radio[0].set_value("Study Insights").run()
    assert not app.exception, app.exception
    assert any(e.label == "Unusual expenses: 1 found, 1 removed" for e in app.main.expander)
    text = " ".join(m.value for m in app.main.markdown)
    assert "typing mistake" in text and "outlier1" not in text
    shares = next(d for d in app.dataframe if "Group total (USD)" in d.value.columns).value
    assert shares["Group total (USD)"].sum() == pytest.approx(sum(NORMAL_FOOD))
