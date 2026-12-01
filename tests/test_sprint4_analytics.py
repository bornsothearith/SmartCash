from datetime import date

import pandas as pd
import pytest

from smartcash import analytics, auth, db
from smartcash import transactions as tx
from smartcash.ui import charts


def test_period_kpis_match_direct_sql_and_previous_period(tmp_path):
    conn = db.connect(tmp_path / "analytics.db")
    uid = auth.create_user(conn, "analytics", "secret123", "secret123")
    for day, kind, amount in [(date(2026, 1, 1), "income", 100),
                              (date(2026, 1, 2), "expense", 30),
                              (date(2025, 12, 30), "expense", 10)]:
        category = "Allowance" if kind == "income" else "Transport"
        tx.add_transaction(conn, uid, tx.Transaction(day, kind, amount, "USD", category, "Cash"))
    result = analytics.period_metrics(conn, uid, date(2026, 1, 1), date(2026, 1, 3))
    direct = conn.execute("SELECT SUM(CASE WHEN tx_type='income' THEN amount ELSE 0 END) income, "
                          "SUM(CASE WHEN tx_type='expense' THEN amount ELSE 0 END) spending "
                          "FROM transactions WHERE user_id=? AND tx_date BETWEEN ? AND ?",
                          (uid, "2026-01-01", "2026-01-03")).fetchone()
    assert result["current"]["income"] == direct["income"] == 100
    assert result["current"]["spending"] == direct["spending"] == 30
    assert result["current"]["net"] == 70
    assert result["current"]["savings_rate"] == 70
    assert result["previous"]["spending"] == 10


def test_weekly_trend_moving_average_and_zero_scale():
    rows = [{"tx_date": "2026-01-05", "tx_type": "expense", "usd": 10},
            {"tx_date": "2026-01-19", "tx_type": "expense", "usd": 30}]
    trend = charts.spending_trend(rows, date(2026, 1, 5), date(2026, 1, 25))
    assert trend.usd.tolist() == [10, 0, 30]
    assert trend.moving_average.tolist() == [10, 5, pytest.approx(13.33)]
    spec = charts.spending_trend_chart(trend).to_dict()
    assert spec["layout"]["yaxis"]["rangemode"] == "tozero"
    assert spec["layout"]["yaxis"]["title"]["text"] == "Spending (USD)"
    assert "$%{y:.2f}" in spec["data"][0]["hovertemplate"]


def test_top_seven_categories_plus_other():
    rows = [{"tx_type": "expense", "category": f"C{i}", "usd": 10 - i} for i in range(9)]
    grouped = charts.top_categories_with_other(rows, 7)
    assert grouped.category.tolist()[-1] == "Other"
    assert len(grouped) == 8 and grouped.iloc[-1].usd == 5


# ---------------- SCG-52: one fixed colour per category, the same on every page ----------------
def _bar_colours(spec):
    """{category: colour} exactly as the chart will draw it (read from the chart spec)."""
    for layer in spec.get("layer", [spec]):
        colour = layer.get("encoding", {}).get("color", {})
        scale = colour.get("scale", {})
        if colour.get("field") == "category" and "domain" in scale:
            return dict(zip(scale["domain"], scale["range"]))
    raise AssertionError("no category colour scale in this chart")


def _drawn(spec, categories):
    mapping = _bar_colours(spec)
    return {c: mapping[c] for c in categories}


SOME = ["Transport", "Food & drinks", "Groceries", "Rent & utilities"]


def test_every_spending_category_has_a_fixed_colour():
    assert set(tx.EXPENSE_CATEGORIES) <= set(charts.CATEGORY_COLORS)
    assert "Other" in charts.CATEGORY_COLORS
    # the 8 named colours are all different (the rare ones share neutral grey on purpose)
    named = [c for c in charts.CATEGORY_COLORS.values() if c != charts.NEUTRAL]
    assert len(named) == len(set(named)) == 8


@pytest.mark.parametrize("make", ["bars", "share"])
def test_each_chart_draws_the_fixed_colour(make):
    frame = pd.DataFrame({"category": SOME, "usd": [40, 30, 20, 10],
                          "share_percent": [40, 30, 20, 10]})
    spec = (charts.category_bars_chart(frame) if make == "bars"
            else charts.category_share_chart(frame)).to_dict()
    assert _drawn(spec, SOME) == {c: charts.CATEGORY_COLORS[c] for c in SOME}


def test_colour_follows_the_category_not_its_rank():
    big_first = pd.DataFrame({"category": SOME, "usd": [40, 30, 20, 10]})
    reversed_ = pd.DataFrame({"category": SOME[::-1], "usd": [40, 30, 20, 10]})   # ranks flipped
    only_two = pd.DataFrame({"category": ["Groceries", "Transport"], "usd": [9, 1]})
    a = _drawn(charts.category_bars_chart(big_first).to_dict(), SOME)
    b = _drawn(charts.category_bars_chart(reversed_).to_dict(), SOME)
    c = _drawn(charts.category_bars_chart(only_two).to_dict(), ["Groceries", "Transport"])
    assert a == b
    assert c == {k: a[k] for k in c}


def test_same_category_same_colour_on_overview_and_other_category_chart(tmp_path, monkeypatch):
    """Overview's category chart (read from the running app) uses exactly the same colours
    as the other category chart (Category share). Study Insights is hidden for now."""
    import json
    from datetime import timedelta
    from streamlit.testing.v1 import AppTest
    from smartcash import config
    cats = ["Transport", "Food & drinks", "Groceries"]
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "pages.db")
    conn = db.connect()
    uid = auth.create_user(conn, "colours", "secret123", "secret123")
    for i, (cat, usd) in enumerate(zip(cats, [9, 7, 3])):
        tx.add_transaction(conn, uid, tx.Transaction(date.today() - timedelta(days=i), "expense",
                                                     usd, "USD", cat, "Cash"))
    app = AppTest.from_file("../app.py", default_timeout=60)
    app.session_state["user"] = {"id": uid, "username": "colours"}
    app.session_state["page"] = "Overview"
    app.run()
    assert not app.exception, app.exception
    overview = None
    for chart in app.get("vega_lite_chart"):
        try:
            overview = _drawn(json.loads(chart.proto.spec), cats)
            break
        except (AssertionError, KeyError):
            continue
    assert overview, "no category chart on Overview"

    shares = pd.DataFrame({"category": cats[::-1], "usd": [3, 7, 9],      # different order
                           "share_percent": [15.8, 36.8, 47.4]})
    other = _drawn(charts.category_share_chart(shares).to_dict(), cats)
    assert overview == other == {c: charts.CATEGORY_COLORS[c] for c in cats}


def test_existing_other_is_combined_into_one_bar():
    rows = [{"tx_type": "expense", "category": f"C{i}", "usd": 10 - i} for i in range(9)]
    rows.append({"tx_type": "expense", "category": "Other", "usd": 20})
    grouped = charts.top_categories_with_other(rows, 7)
    assert grouped.category.tolist().count("Other") == 1
    assert len(grouped) == 8
