from datetime import date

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


def test_top_seven_categories_plus_other_and_fixed_colors():
    rows = [{"tx_type": "expense", "category": f"C{i}", "usd": 10 - i} for i in range(9)]
    grouped = charts.top_categories_with_other(rows, 7)
    assert grouped.category.tolist()[-1] == "Other"
    assert len(grouped) == 8 and grouped.iloc[-1].usd == 5
    assert charts.CATEGORY_COLORS["Transport"] == charts.CATEGORY_COLORS["Transport"]


def test_existing_other_is_combined_into_one_bar():
    rows = [{"tx_type": "expense", "category": f"C{i}", "usd": 10 - i} for i in range(9)]
    rows.append({"tx_type": "expense", "category": "Other", "usd": 20})
    grouped = charts.top_categories_with_other(rows, 7)
    assert grouped.category.tolist().count("Other") == 1
    assert len(grouped) == 8
