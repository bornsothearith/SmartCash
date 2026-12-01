"""SCG-45 / SC-33 H2: assumptions, test choice, p-value and effect size."""
from datetime import date, timedelta

import pandas as pd
import pytest

from smartcash import statistical_tests as st
from smartcash import study_insights as study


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
