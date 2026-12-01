"""SCG-45 / SC-33 H2: assumptions, test choice, p-value and effect size."""
from datetime import date, timedelta

import pandas as pd
import pytest

from smartcash import auth, db, statistical_tests as st
from smartcash import study_insights as study
from smartcash import transactions as tx


# Two normal groups with similar spread. ---------- Student's t-test
NORMAL_WEEKDAY = [8, 9.5, 10, 11, 10.5, 9, 10.2, 9.8, 10.4, 9.6]
NORMAL_WEEKEND = [12, 11.5, 13, 12.5, 11.8, 12.2, 11.9, 12.8, 12.1, 12.3]

# Two clearly skewed groups. ----------------------- Mann-Whitney U
SKEWED_WEEKDAY = [1, 1, 1, 1, 1, 1, 1, 1, 2, 3]
SKEWED_WEEKEND = [5, 5, 5, 5, 5, 5, 5, 5, 20, 25]

# Normal, but the weekend group is much more spread out. ---- Welch
UNEQUAL_WEEKDAY = [9.5, 10.5, 9.8, 10.2, 10.1, 9.9, 10.3, 9.7, 10.4, 9.6]
UNEQUAL_WEEKEND = [4, 18, 7, 20, 3, 16, 9, 22, 5, 19]


def test_normal_equal_variance_uses_student_t_and_cohens_d():
    result = st.compare_day_types(NORMAL_WEEKDAY, NORMAL_WEEKEND)
    assert result["test"] == "Student's t-test"
    assert result["assumptions"]["normality"]["Weekday"]["normal"] is True
    assert result["assumptions"]["normality"]["Weekend"]["normal"] is True
    assert result["assumptions"]["equal_variance"]["equal"] is True
    assert "calendar day" in result["assumptions"]["independence"]["design"]
    assert result["p_value"] < 0.001
    assert result["significant"] is True
    assert result["effect"]["name"] == "Cohen's d"
    assert result["effect"]["value"] > 0.8               # weekend is clearly higher
    assert result["effect"]["magnitude"] == "large"
    assert result["mean_difference"] == pytest.approx(2.41, abs=0.02)


def test_skewed_groups_use_mann_whitney_and_rank_biserial():
    result = st.compare_day_types(SKEWED_WEEKDAY, SKEWED_WEEKEND)
    assert result["test"] == "Mann-Whitney U test"
    assert result["assumptions"]["normality"]["Weekday"]["normal"] is False
    assert result["p_value"] < 0.001
    assert result["effect"]["name"] == "Rank-biserial r"
    assert result["effect"]["value"] == pytest.approx(1.0)   # every weekend day above
    assert result["mean_difference"] > 0


def test_normal_but_unequal_variance_uses_welch():
    result = st.compare_day_types(UNEQUAL_WEEKDAY, UNEQUAL_WEEKEND)
    assert result["test"] == "Welch's t-test"
    assert result["assumptions"]["equal_variance"]["equal"] is False
    assert result["effect"]["name"] == "Cohen's d"


def test_effect_direction_is_negative_when_weekend_is_lower():
    result = st.compare_day_types(NORMAL_WEEKEND, NORMAL_WEEKDAY)
    assert result["mean_difference"] < 0
    assert result["effect"]["value"] < 0


def test_too_few_days_are_refused():
    with pytest.raises(ValueError, match="at least 3"):
        st.compare_day_types([1, 2], [3, 4, 5])


def test_weekend_spending_test_builds_daily_groups_from_study_frame():
    start = date(2026, 11, 2)                    # a Monday
    rows = []
    for offset in range(14):                     # two full weeks
        day = start + timedelta(days=offset)
        amount = 20 if day.weekday() >= 5 else 5
        rows.append({"tx_date": day, "category": "Food & drinks", "usd": amount})
    frame = pd.DataFrame(rows)

    daily = study.daily_spending(frame, people=1)
    assert set(daily.day_type) == {"Weekday", "Weekend"}
    assert len(daily) == 14

    result = st.weekend_spending_test(frame, people=1)
    assert result["n"] == {"Weekday": 10, "Weekend": 4}
    assert result["mean"]["Weekday"] == pytest.approx(5)
    assert result["mean"]["Weekend"] == pytest.approx(20)
    assert result["unit"].startswith("one calendar day")


def test_format_result_reports_assumptions_test_p_and_effect():
    report = st.format_result(st.compare_day_types(NORMAL_WEEKDAY, NORMAL_WEEKEND))
    for expected in ["Shapiro-Wilk", "Levene", "Independence", "Test used:",
                     "Test statistic", "p-value", "Effect size:",
                     "Student's t-test", "Cohen's d"]:
        assert expected in report


# ---------------- SCG-47 / SC-35: H1 spending after payday ----------------
def _seed_diary_user(conn, username, start, days, income_offsets, *,
                     post_amount=15.0, other_amount=4.0, is_demo=False):
    uid = auth.create_user(conn, username, "secret123", "secret123")
    income_set = set(income_offsets)
    for offset in range(days):
        day = start + timedelta(days=offset)
        if offset in income_set:
            tx.add_transaction(
                conn, uid,
                tx.Transaction(day, "income", 100, "USD", "Allowance", "Cash"),
                is_demo=is_demo,
            )
        since = [offset - i for i in income_offsets if i <= offset]
        is_post = bool(since) and min(since) < st.POST_PAYDAY_DAYS
        amount = post_amount if is_post else other_amount
        tx.add_transaction(
            conn, uid,
            tx.Transaction(day, "expense", amount, "USD", "Food & drinks", "Cash"),
            is_demo=is_demo,
        )
    return uid


def test_h1_normal_higher_post_payday_supports_warning():
    result = st.compare_payday_windows(NORMAL_WEEKDAY, NORMAL_WEEKEND)
    assert result["test"] == "Student's t-test"
    assert result["alternative"] == "greater"
    assert result["p_value"] < 0.001
    assert result["significant"] is True
    assert result["should_warn"] is True
    assert result["effect"]["name"] == "Cohen's d"
    assert result["effect"]["value"] > 0.8
    assert result["effect"]["magnitude"] == "large"


def test_h1_skewed_and_unequal_variance_select_appropriate_tests():
    skewed = st.compare_payday_windows(SKEWED_WEEKDAY, SKEWED_WEEKEND)
    assert skewed["test"] == "Mann-Whitney U test"
    assert skewed["effect"]["name"] == "Rank-biserial r"
    assert skewed["effect"]["value"] == pytest.approx(1.0)
    assert skewed["should_warn"] is True

    welch = st.compare_payday_windows(UNEQUAL_WEEKDAY, UNEQUAL_WEEKEND)
    assert welch["test"] == "Welch's t-test"
    assert welch["assumptions"]["equal_variance"]["equal"] is False


def test_h1_one_sided_does_not_warn_when_post_payday_is_lower():
    result = st.compare_payday_windows(NORMAL_WEEKEND, NORMAL_WEEKDAY)
    assert result["mean_difference"] < 0
    assert result["effect"]["value"] < 0
    assert result["p_value"] > 0.5
    assert result["significant"] is False
    assert result["should_warn"] is False


def test_payday_daily_spending_anonymizes_and_counts_zero_spend_days(tmp_path):
    conn = db.connect(tmp_path / "diary.db")
    try:
        start = date(2026, 9, 1)
        u1 = auth.create_user(conn, "alice_h1", "secret123", "secret123")
        u2 = auth.create_user(conn, "bob_h1", "secret123", "secret123")
        u3 = auth.create_user(conn, "no_income_u3", "secret123", "secret123")

        # User 1: income day 0, expenses day 0 ($12) and day 5 ($3); days 1-4 are $0
        tx.add_transaction(conn, u1, tx.Transaction(start, "income", 50, "USD", "Allowance", "Cash"))
        tx.add_transaction(conn, u1, tx.Transaction(start, "expense", 12, "USD", "Food & drinks", "Cash"))
        tx.add_transaction(conn, u1, tx.Transaction(start + timedelta(days=5), "expense", 3, "USD", "Transport", "Cash"))

        # User 2: income day 2 (different payday!), expense day 2 ($10)
        tx.add_transaction(conn, u2, tx.Transaction(start + timedelta(days=2), "income", 50, "USD", "Allowance", "Cash"))
        tx.add_transaction(conn, u2, tx.Transaction(start + timedelta(days=2), "expense", 10, "USD", "Food & drinks", "Cash"))
        tx.add_transaction(conn, u2, tx.Transaction(start + timedelta(days=6), "expense", 2, "USD", "Food & drinks", "Cash"))

        # User 3: no income at all -> skipped from payday window labelling
        tx.add_transaction(conn, u3, tx.Transaction(start, "expense", 99, "USD", "Food & drinks", "Cash"))

        frame, people = study.group_diary_transactions(conn)
        assert people == 3
        assert set(frame.columns) == {"participant", "tx_date", "tx_type", "category", "usd"}
        assert "alice_h1" not in set(frame["participant"])

        daily = study.payday_daily_spending(frame, window_days=3)
        assert set(daily["participant"]) == {"P1", "P2"}
        p1 = daily[daily.participant == "P1"].set_index("day")
        assert len(p1) == 6
        assert p1.loc[start, "window"] == st.POST_PAYDAY
        assert p1.loc[start + timedelta(days=2), "window"] == st.POST_PAYDAY
        assert p1.loc[start + timedelta(days=2), "usd"] == 0.0
        assert p1.loc[start + timedelta(days=3), "window"] == st.OTHER_DAYS
    finally:
        conn.close()


def test_h1_requires_full_diary_after_week_6_and_real_data_by_default(tmp_path):
    conn = db.connect(tmp_path / "short.db")
    try:
        start = date(2026, 9, 1)
        # Only 35 days (Week 5) of real diary data -> rejected
        _seed_diary_user(conn, "week5_user", start, 35, [0, 14, 28])
        with pytest.raises(ValueError, match="Week 6"):
            st.payday_spending_test(conn)
    finally:
        conn.close()

    demo_only = db.connect(tmp_path / "demo_only.db")
    try:
        # 56 days, but all rows marked is_demo=1 -> refused when include_demo=False
        _seed_diary_user(demo_only, "demo_user", date(2026, 9, 1), 56, [0, 14, 28, 42], is_demo=True)
        with pytest.raises(ValueError, match="No real diary"):
            st.payday_spending_test(demo_only)
        preview = st.payday_spending_test(demo_only, include_demo=True)
        assert preview["diary_summary"]["include_demo"] is True
        assert preview["should_warn"] is True
    finally:
        demo_only.close()


def test_h1_full_diary_after_week_6_end_to_end_and_report(tmp_path):
    conn = db.connect(tmp_path / "full.db")
    try:
        start = date(2026, 9, 1)
        _seed_diary_user(conn, "diary_u1", start, 49, [0, 14, 28, 42],
                         post_amount=14.0, other_amount=4.0, is_demo=False)
        _seed_diary_user(conn, "diary_u2", start, 49, [5, 19, 33, 47],
                         post_amount=12.0, other_amount=3.5, is_demo=False)
        # Demo row should be excluded from the real diary test
        _seed_diary_user(conn, "fake_demo", start, 49, [0, 14, 28, 42],
                         post_amount=1.0, other_amount=99.0, is_demo=True)

        result = st.payday_spending_test(conn)
        assert result["diary_summary"]["days"] == 49
        assert result["diary_summary"]["participants"] == 2
        assert result["diary_summary"]["include_demo"] is False
        assert result["significant"] is True
        assert result["should_warn"] is True
        assert result["mean"][st.POST_PAYDAY] > result["mean"][st.OTHER_DAYS]
        assert result["effect"]["value"] > 0

        report = st.format_payday_result(result)
        for expected in ["H1:", "full real diary data", "49 days", "Shapiro-Wilk",
                         "Levene", "Test used:", "Effect size:",
                         "post-payday spending warning"]:
            assert expected in report
    finally:
        conn.close()
