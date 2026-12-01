"""SCG-53 Overview filters, SCG-54 Study insights, SCG-56 Monthly budgets."""
import re
from datetime import date, timedelta

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from smartcash import analytics, auth, budgets, config, db
from smartcash import study_insights as study
from smartcash import transactions as tx

PW = "secret123"


def expense(amount, category="Transport", day=None, currency="USD", tx_type="expense"):
    return tx.Transaction(day or date.today(), tx_type, amount, currency, category, "Cash", "")


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "s5.db")
    yield c
    c.close()


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    return AppTest.from_file("../app.py", default_timeout=30)


def login(app, name="tester5"):
    c = db.connect()
    uid = auth.create_user(c, name, PW, PW)
    app.session_state["user"] = {"id": uid, "username": name}
    return c, uid


def go(app, page):
    app.run()
    app.sidebar.radio[0].set_value(page).run()
    assert not app.exception, app.exception


def button(app, label):
    return next(b for b in app.button if b.label == label)


def markdown(app):
    return " ".join(m.value for m in app.markdown)


def category_select(app):
    return next(s for s in app.selectbox if s.label == "Category")


# ---------------- SCG-56 budgets ----------------
def test_month_helpers():
    assert budgets.month_key(date(2026, 11, 30)) == "2026-11"
    assert budgets.month_end("2026-12") == date(2026, 12, 31)
    assert budgets.month_end("2028-02") == date(2028, 2, 29)


def test_budgets_are_saved_per_month_and_user(conn):
    a = auth.create_user(conn, "alice1", PW, PW)
    b = auth.create_user(conn, "bobby1", PW, PW)
    budgets.save_budget(conn, a, "2026-11", "Transport", 45)
    budgets.save_budget(conn, a, "2026-11", "Transport", 60)        # update, not a second row
    budgets.save_budget(conn, a, "2026-12", "Groceries", 80)
    assert budgets.list_budgets(conn, a, "2026-11") == {"Transport": 60.0}
    assert budgets.list_budgets(conn, a, "2026-12") == {"Groceries": 80.0}
    assert budgets.list_budgets(conn, b, "2026-11") == {}
    budgets.delete_budget(conn, a, "2026-11", "Transport")
    assert budgets.list_budgets(conn, a, "2026-11") == {}


def test_free_users_get_three_budgets_a_month(conn):
    uid = auth.create_user(conn, "carol1", PW, PW)
    for cat in ["Transport", "Groceries", "Education"]:
        budgets.save_budget(conn, uid, "2026-11", cat, 10)
    with pytest.raises(ValueError, match="up to 3"):
        budgets.save_budget(conn, uid, "2026-11", "Health", 10)
    budgets.save_budget(conn, uid, "2026-11", "Transport", 99)       # changing one is fine
    budgets.save_budget(conn, uid, "2026-12", "Health", 10)          # new month, new 3
    assert len(budgets.list_budgets(conn, uid, "2026-11")) == 3


@pytest.mark.parametrize("category,limit", [("Allowance", 10), ("Transport", 0), ("Nope", 5)])
def test_bad_budgets_are_rejected(conn, category, limit):
    uid = auth.create_user(conn, "dave11", PW, PW)
    with pytest.raises(ValueError):
        budgets.save_budget(conn, uid, "2026-11", category, limit)


def test_budget_status():
    assert budgets.status(10, 100)[0] == "On track"
    assert budgets.status(85, 100)[:2] == ("Watch", "orange")
    assert budgets.status(120, 100) == ("Over budget", "red", 1.0)


def test_budget_page_saves_for_good_and_stops_at_three(app):
    c, uid = login(app)
    go(app, "Budgets")
    assert any("No budgets" in i.value for i in app.info)
    for cat in ["Transport", "Groceries", "Education"]:
        category_select(app).set_value(cat)
        app.number_input[0].set_value(40)
        button(app, "Save budget").click().run()
        assert not app.exception
    month = budgets.month_key(date.today())
    assert set(budgets.list_budgets(c, uid, month)) == {"Transport", "Groceries", "Education"}
    assert "3 of 3 budgets used" in " ".join(x.value for x in app.caption)
    # When full, the form only offers the categories that already have a budget.
    assert set(category_select(app).options) == {"Transport", "Groceries", "Education"}
    # Budgets survive logging out: a brand-new session still sees them.
    again = AppTest.from_file("../app.py", default_timeout=30)
    again.session_state["user"] = {"id": uid, "username": "tester5"}
    go(again, "Budgets")
    assert "Groceries" in markdown(again)


def test_budget_can_be_removed(app):
    c, uid = login(app)
    budgets.save_budget(c, uid, budgets.month_key(date.today()), "Transport", 45)
    go(app, "Budgets")
    button(app, "Remove").click().run()
    assert not app.exception
    assert budgets.list_budgets(c, uid, budgets.month_key(date.today())) == {}


def test_budget_shows_money_left(app):
    c, uid = login(app)
    tx.add_transaction(c, uid, expense(50, "Transport"))
    budgets.save_budget(c, uid, budgets.month_key(date.today()), "Transport", 45)
    go(app, "Budgets")
    html = markdown(app)
    assert "\\$50.00 of \\$45.00" in html and "\\$5.00 over" in html and "Over budget" in html


# ---------------- SCG-53 overview filters ----------------
def test_month_periods():
    periods = analytics.month_periods(date(2026, 11, 30), months=3)
    assert [p[0] for p in periods] == ["Last 30 days", "November 2026", "October 2026",
                                       "September 2026"]
    assert periods[1][1:] == (date(2026, 11, 1), date(2026, 11, 30))
    assert periods[2][1:] == (date(2026, 10, 1), date(2026, 10, 31))
    assert analytics.month_periods(date(2026, 11, 10), 1)[1][2] == date(2026, 11, 10)


def test_period_metrics_category_filter(conn):
    uid = auth.create_user(conn, "erin11", PW, PW)
    today = date.today()
    tx.add_transaction(conn, uid, expense(10, "Transport"))
    tx.add_transaction(conn, uid, expense(30, "Groceries"))
    all_ = analytics.period_metrics(conn, uid, today, today)["current"]
    some = analytics.period_metrics(conn, uid, today, today, ["Transport"])["current"]
    assert all_["spending"] == pytest.approx(40) and some["spending"] == pytest.approx(10)


def test_overview_filters_update_every_card_and_chart(app):
    c, uid = login(app)
    tx.add_transaction(c, uid, expense(10, "Transport"))
    tx.add_transaction(c, uid, expense(30, "Groceries"))
    go(app, "Overview")
    assert app.metric[1].value == "$40.00"
    app.multiselect(key="ov_categories").set_value(["Transport"]).run()
    assert not app.exception
    assert app.metric[1].label == "Spending (selected)" and app.metric[1].value == "$10.00"
    # Both charts' data tables now only hold Transport spending.
    tables = [d.value for d in app.dataframe]
    assert tables[0].iloc[:, 1].sum() == pytest.approx(10)
    assert list(tables[1].Category) == ["Transport"]


def test_overview_month_choice_hides_other_months(app):
    c, uid = login(app)
    old = date.today().replace(day=1) - timedelta(days=40)
    tx.add_transaction(c, uid, expense(25, "Transport", day=old))
    go(app, "Overview")
    app.selectbox(key="ov_period").set_value(f"{date.today():%B %Y}").run()
    assert app.metric[1].value == "$0.00"
    assert any("No spending matches" in i.value for i in app.info)
    app.selectbox(key="ov_period").set_value(f"{old:%B %Y}").run()
    assert app.metric[1].value == "$25.00"


def test_overview_custom_dates(app):
    login(app)
    go(app, "Overview")
    app.selectbox(key="ov_period").set_value("Custom dates").run()
    assert not app.exception and app.date_input(key="ov_dates")


# ---------------- SCG-54 study insights ----------------
def test_study_aggregates_whole_group(conn):
    a = auth.create_user(conn, "fran11", PW, PW)
    b = auth.create_user(conn, "gina11", PW, PW)
    monday = date(2026, 11, 2)           # a Monday; Saturday is 7 Nov
    tx.add_transaction(conn, a, expense(10, "Transport", monday))
    tx.add_transaction(conn, b, expense(30, "Groceries", monday))
    tx.add_transaction(conn, b, expense(20, "Groceries", monday + timedelta(days=5)))
    tx.add_transaction(conn, a, expense(99, "Allowance", monday, tx_type="income"))  # ignored
    frame, people = study.group_expenses(conn)
    assert people == 2 and len(frame) == 3
    assert set(frame.columns) == {"tx_date", "category", "usd"}     # no user ids or notes

    shares = study.category_share(frame)
    assert list(shares.category) == ["Groceries", "Transport"]
    assert list(shares.share_percent) == [pytest.approx(83.3), pytest.approx(16.7)]

    curve = study.payday_curve(frame, people).set_index("day_of_month").usd
    assert curve[2] == pytest.approx(20)      # $40 on day 2 / 2 people
    assert curve[7] == pytest.approx(10)
    assert curve[4] == 0                       # days with no spending count too

    split = study.weekday_vs_weekend(frame, people).set_index("day_type").usd
    assert split["Weekday"] == pytest.approx(4)   # $40 over 5 weekdays / 2 people
    assert split["Weekend"] == pytest.approx(10)  # $20 on the 1 weekend day (Sat) / 2 people


def test_study_empty():
    empty = pd.DataFrame(columns=["tx_date", "category", "usd"])
    assert study.payday_curve(empty, 0).empty and study.category_share(empty).empty


def test_study_page_combines_users_without_names(app, monkeypatch):
    monkeypatch.setenv("SMARTCASH_SHOW_STUDY_INSIGHTS", "1")   # page is hidden by default
    c, uid = login(app)
    other = auth.create_user(c, "secretname", PW, PW)
    # Real (non-demo) rows: demo data is left out of the findings since SCG-29.
    for i in range(10):
        tx.add_transaction(c, uid, expense(3 + i, "Transport", date.today() - timedelta(days=i)))
    tx.add_transaction(c, other, expense(5, "Health"))
    go(app, "Study Insights")
    html = " ".join(m.value for m in app.main.markdown)   # the page, not the sidebar
    assert ">2<" in html                                   # two people in the group
    assert "secretname" not in html and "tester5" not in html
    assert len(app.get("vega_lite_chart")) == 3      # payday, weekday/weekend, share
    assert any("Statistical test (H1: spending after payday)" in e.label for e in app.expander)
    assert any("Statistical test (H2: weekday vs weekend)" in e.label for e in app.expander)   # SCG-45


def test_study_page_runs_h1_test_on_full_real_diary_data(app, monkeypatch):
    monkeypatch.setenv("SMARTCASH_SHOW_STUDY_INSIGHTS", "1")   # page is hidden by default
    c, uid = login(app)
    other = auth.create_user(c, "real_peer_2", PW, PW)
    start = date.today() - timedelta(days=48)       # 49 days (after Week 6)
    for u_id, shift in [(uid, 0), (other, 4)]:
        for offset in range(49):
            day = start + timedelta(days=offset)
            if offset % 14 == shift:
                tx.add_transaction(c, u_id, expense(100, "Allowance", day, tx_type="income"))
            since = (offset - shift) % 14
            amount = 16 if (offset >= shift and since < 3) else 4
            tx.add_transaction(c, u_id, expense(amount, "Food & drinks", day))
    go(app, "Study Insights")
    html = " ".join(m.value for m in app.main.markdown)
    assert "H1: do people spend more right after income arrives?" in html
    assert "full real diary data covering 49 days" in html
    assert "Effect size:" in html
    assert "Post-payday warning supported" in " ".join(w.value for w in app.warning)
    assert "real_peer_2" not in html and "tester5" not in html


# ---------------- SCG-57 budget vs actual ----------------
def test_budget_vs_actual_bar_left_and_red_when_over(app):
    """Progress bar per category; amount left shown; turns red when over."""
    c, uid = login(app)
    month = budgets.month_key(date.today())
    tx.add_transaction(c, uid, expense(10, "Transport"))
    tx.add_transaction(c, uid, expense(90, "Groceries"))
    budgets.save_budget(c, uid, month, "Transport", 40)
    budgets.save_budget(c, uid, month, "Groceries", 60)
    go(app, "Budgets")
    blocks = {m.value.split("**")[1]: m.value 
              for m in app.main.markdown if m.value.startswith("**")}
    transport, groceries = blocks["Transport"], blocks["Groceries"]
    assert "\\$30.00 left" in transport and "sc-budget-fill green" in transport
    assert "width:25%" in transport                         # $10 of $40 used
    assert "\\$30.00 over" in groceries and "sc-budget-fill red" in groceries
    assert "width:100%" in groceries                        # bar stays full, never overflows


# ---------------- SCG-62 forecast page ----------------
def _weeks(values):
    start = date(2026, 9, 7)               # a Monday
    return pd.DataFrame({"usd": values,
                         "week_label": [f"week {i + 1}" for i in range(len(values))],
                         "week_start": [start + timedelta(weeks=i) for i in range(len(values))]})


def test_forecast_accuracy_replays_past_weeks():
    from smartcash.ui import charts
    acc = charts.forecast_accuracy(_weeks([10, 20, 30, 40, 50, 20]))
    checks = acc["checks"]
    # week 5 estimated from weeks 1-4 = 25 (actual 50); week 6 from weeks 2-5 = 35 (actual 20)
    assert list(checks.estimate) == [25, 35] and list(checks.actual) == [50, 20]
    assert list(checks.off_by) == [25, 15]
    assert acc["mae"] == 20 and acc["percent"] == round(20 / 35 * 100)


def test_forecast_accuracy_needs_history():
    from smartcash.ui import charts
    assert charts.forecast_accuracy(_weeks([10, 20, 30, 40])) is None
    assert charts.forecast_accuracy(_weeks([0, 0, 0, 0, 5])) is None   # no estimate possible


def test_forecast_page_shows_chart_accuracy_and_estimate_note(app):
    c, uid = login(app)
    monday = date.today() - timedelta(days=date.today().weekday())
    for weeks_ago, amount in enumerate([12, 20, 16, 30, 18, 25, 22, 14], start=1):
        tx.add_transaction(c, uid, expense(amount, "Transport", monday - timedelta(weeks=weeks_ago)))
    go(app, "Forecast")
    html = " ".join(m.value for m in app.main.markdown)
    assert len(app.get("vega_lite_chart")) == 1                 # history + forecast chart
    assert "Usually off by" in html and "past weeks" in html     # accuracy
    assert "This is an estimate." in html                        # short estimate note
    assert any(e.label == "How accurate has it been?" for e in app.expander)


def test_forecast_page_says_accuracy_not_yet_with_little_history(app):
    c, uid = login(app)
    last_sunday = date.today() - timedelta(days=date.today().weekday() + 1)
    tx.add_transaction(c, uid, expense(12, "Transport", last_sunday))   # only last full week
    go(app, "Forecast")
    html = " ".join(m.value for m in app.main.markdown)
    assert "Not yet" in html and "This is an estimate." in html


# ---------------- SCG-64 plan switch for demo ----------------
from smartcash import plans  # noqa: E402


LOCK = "class='sc-lock'"    # the lock box itself, not the CSS rule


def premium_on(app):
    app.sidebar.toggle(key="premium_demo").set_value(True).run()
    assert not app.exception


def test_plan_rules():
    assert plans.budget_limit(plans.FREE) == 3 and plans.budget_limit(plans.PREMIUM) is None
    free = {r["Feature"]: r["Your plan"] for r in plans.feature_rows(plans.FREE)}
    premium = {r["Feature"]: r["Your plan"] for r in plans.feature_rows(plans.PREMIUM)}
    assert free["Forecast likely range"] == "🔒 Premium" and premium["Forecast likely range"] == "Yes"
    assert free["Savings goals"] == "🔒 Premium"
    assert premium["Savings goals"] == "Yes"                    # built in SCG-76
    assert premium["Monthly PDF/CSV reports"] == "Yes"         # built in SCG-77
    assert premium["Forecast by category"] == "Coming soon"          # honest: SCG-78 not built
    assert free["Monthly category budgets"] == "Up to 3 a month"
    assert premium["Monthly category budgets"] == "No limit"


def test_premium_has_no_budget_limit(conn):
    uid = auth.create_user(conn, "harry1", PW, PW)
    cats = ["Transport", "Groceries", "Education", "Health", "Other"]
    for cat in cats:
        budgets.save_budget(conn, uid, "2026-11", cat, 10, max_budgets=None)
    assert len(budgets.list_budgets(conn, uid, "2026-11")) == 5
    with pytest.raises(ValueError, match="Premium"):
        budgets.save_budget(conn, uid, "2026-11", "Groceries", 5) or \
            budgets.save_budget(conn, uid, "2026-11", "Phone & internet", 5)


def test_app_starts_free_and_toggle_switches_plan(app):
    login(app)
    go(app, "Plans")
    assert app.sidebar.toggle(key="premium_demo").value is False
    table = app.dataframe[0].value
    assert "🔒 Premium" in set(table["Your plan"])
    assert "no real payments" in " ".join(c.value for c in app.caption)
    premium_on(app)
    table = app.dataframe[0].value
    assert "🔒 Premium" not in set(table["Your plan"])
    assert any("**Premium**" in c.value for c in app.sidebar.caption)


def test_forecast_range_locked_on_free_and_shown_on_premium(app):
    c, uid = login(app)
    monday = date.today() - timedelta(days=date.today().weekday())
    for weeks_ago, amount in enumerate([12, 20, 16, 30], start=1):
        tx.add_transaction(c, uid, expense(amount, "Transport", monday - timedelta(weeks=weeks_ago)))
    go(app, "Forecast")
    html = " ".join(m.value for m in app.main.markdown)
    shown = re.compile(r"\$[\d,]+ - \$[\d,]+")                       # a "$low - $high" range
    assert "🔒 Premium" in html and not shown.search(html) and LOCK in html
    premium_on(app)
    html = " ".join(m.value for m in app.main.markdown)
    assert shown.search(html) and LOCK not in html


def test_budgets_locked_at_three_on_free_but_not_on_premium(app):
    c, uid = login(app)
    month = budgets.month_key(date.today())
    for cat in ["Transport", "Groceries", "Education"]:
        budgets.save_budget(c, uid, month, cat, 20)
    go(app, "Budgets")
    assert LOCK in " ".join(m.value for m in app.main.markdown)
    premium_on(app)
    assert LOCK not in " ".join(m.value for m in app.main.markdown)
    category_select(app).set_value("Health")
    app.number_input[0].set_value(15)
    button(app, "Save budget").click().run()
    assert not app.exception
    assert len(budgets.list_budgets(c, uid, month)) == 4
    assert "4 budgets (no limit on Premium)" in " ".join(x.value for x in app.caption)


# ---------------- SCG-65 Premium forecast range from model errors ----------------
def test_likely_range_uses_past_errors():
    from smartcash.ui import charts
    weekly = _weeks([10, 20, 30, 40, 50, 20])
    fc, acc = charts.forecast(weekly), charts.forecast_accuracy(weekly)
    rng = charts.likely_range(fc, acc)
    # estimate = mean(30, 40, 50, 20) = 35; past errors 25 and 15 -> MAE 20 -> 15 to 55
    assert (rng["low"], rng["high"]) == (15, 55) and rng["from_errors"]
    assert (rng["hits"], rng["checked"]) == (1, 2)            # only the 15-off week was inside


def test_likely_range_never_below_zero_and_falls_back_without_history():
    from smartcash.ui import charts
    weekly = _weeks([0, 0, 100, 0, 0, 0])
    rng = charts.likely_range(charts.forecast(weekly), charts.forecast_accuracy(weekly))
    assert rng["low"] == 0 and rng["high"] > 0
    short = _weeks([12, 20, 16, 30])
    rng = charts.likely_range(charts.forecast(short), charts.forecast_accuracy(short))
    assert (rng["low"], rng["high"], rng["from_errors"]) == (12, 30, False)


def test_forecast_range_from_errors_on_premium_only(app):
    c, uid = login(app)
    monday = date.today() - timedelta(days=date.today().weekday())
    for weeks_ago, amount in enumerate([12, 20, 16, 30, 18, 25, 22, 14], start=1):
        tx.add_transaction(c, uid, expense(amount, "Transport", monday - timedelta(weeks=weeks_ago)))
    go(app, "Forecast")
    html = " ".join(m.value for m in app.main.markdown)
    assert "usual error" not in html and LOCK in html                 # Free: locked, no numbers
    chart = app.get("vega_lite_chart")[0].proto.spec
    assert "likely range" not in chart                                 # Free chart: no shading
    premium_on(app)
    html = " ".join(m.value for m in app.main.markdown)
    assert "estimate ± usual error" in html and "past weeks inside" in html and LOCK not in html
    assert "shaded = likely range" in app.get("vega_lite_chart")[0].proto.spec


def test_premium_caption_says_1_budget_not_1_budgets(app):
    c, uid = login(app)
    budgets.save_budget(c, uid, budgets.month_key(date.today()), "Transport", 20)
    go(app, "Budgets")
    premium_on(app)
    captions = " ".join(x.value for x in app.caption)
    assert "1 budget (no limit on Premium)" in captions and "1 budgets" not in captions
