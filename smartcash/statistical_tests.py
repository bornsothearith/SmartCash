"""SCG-45 (internal backlog SC-33): test H2, weekday vs weekend spending.

Question: does spending on weekend days differ from spending on weekdays?

Unit of analysis
----------------
One observation is one calendar day of *group* spending per person, the same
number shown in the Study Insights chart. Days with no spending count as 0.
This avoids letting a person who records many small purchases dominate the test
just because they have more transactions.

Assumptions are checked before a test is chosen:

* Shapiro-Wilk tests whether each group is consistent with a normal distribution.
* Levene's test (median-centred, so it is robust to skew) checks equal variances.

Decision rule
-------------
* both groups normal + equal variances -> Student's independent-samples t-test
* both groups normal + unequal variances -> Welch's t-test
* either group not normal -> Mann-Whitney U test (two-sided)

Effect size is Cohen's d for a t-test and the rank-biserial correlation for the
Mann-Whitney test. A positive effect always means weekend spending was higher.

These tests describe the group, not a causal effect: weekends may differ because
of income timing, free time, or simply which days people chose to record.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from smartcash.study_insights import daily_spending

MIN_DAYS_PER_GROUP = 3
ALPHA = 0.05
WEEKDAY = "Weekday"
WEEKEND = "Weekend"


def _magnitude(value, small, medium, large):
    """Describe an absolute effect size using conventional cut-offs."""
    value = abs(value)
    if value < small:
        return "negligible"
    if value < medium:
        return "small"
    if value < large:
        return "medium"
    return "large"


def _cohen_d(weekday, weekend):
    """Standardised mean difference (weekend - weekday) using the pooled SD."""
    n1, n2 = len(weekday), len(weekend)
    pooled_variance = (((n1 - 1) * np.var(weekday, ddof=1)
                        + (n2 - 1) * np.var(weekend, ddof=1))
                       / (n1 + n2 - 2))
    if pooled_variance <= 0:
        return 0.0
    return float((np.mean(weekend) - np.mean(weekday)) / np.sqrt(pooled_variance))


def _normality(values, alpha):
    """Shapiro-Wilk result for one group; constant data cannot be normal."""
    if len(values) < 3 or np.ptp(values) == 0:
        return {"test": "Shapiro-Wilk", "p_value": None, "normal": False,
                "note": "too few days or no variation"}
    p_value = float(stats.shapiro(values).pvalue)
    return {"test": "Shapiro-Wilk", "p_value": p_value,
            "normal": p_value >= alpha, "note": ""}


def compare_day_types(weekday, weekend, alpha=ALPHA):
    """Compare two independent groups of daily spending and report everything.

    Parameters are plain sequences of USD values (one value per calendar day).
    Returns a dictionary designed to be displayed or tested.
    """
    weekday = np.asarray(list(weekday), dtype=float)
    weekend = np.asarray(list(weekend), dtype=float)
    if len(weekday) < MIN_DAYS_PER_GROUP or len(weekend) < MIN_DAYS_PER_GROUP:
        raise ValueError(
            f"Need at least {MIN_DAYS_PER_GROUP} weekdays and "
            f"{MIN_DAYS_PER_GROUP} weekend days for the test "
            f"(got {len(weekday)} and {len(weekend)}).")

    checks = {WEEKDAY: _normality(weekday, alpha),
              WEEKEND: _normality(weekend, alpha)}
    normal_both = all(item["normal"] for item in checks.values())

    if np.ptp(weekday) == 0 and np.ptp(weekend) == 0:
        equal_variance = None
        variance_p = None
    else:
        variance_p = float(stats.levene(weekday, weekend, center="median").pvalue)
        equal_variance = variance_p >= alpha

    if normal_both:
        if equal_variance is False:
            test = "Welch's t-test"
            tested = stats.ttest_ind(weekday, weekend, equal_var=False)
        else:
            test = "Student's t-test"
            tested = stats.ttest_ind(weekday, weekend, equal_var=True)
        effect_name = "Cohen's d"
        effect = _cohen_d(weekday, weekend)
        effect_magnitude = _magnitude(effect, 0.2, 0.5, 0.8)
        because = ("both groups are consistent with normality and "
                   + ("variances are similar" if equal_variance
                      else "variances differ, so Welch's correction is used"))
    else:
        test = "Mann-Whitney U test"
        tested = stats.mannwhitneyu(weekday, weekend, alternative="two-sided",
                                    method="auto")
        # scipy's U counts weekday values above weekend values; flip it so that
        # a positive effect means weekend spending was higher.
        effect = float(1 - 2 * tested.statistic / (len(weekday) * len(weekend)))
        effect_name = "Rank-biserial r"
        effect_magnitude = _magnitude(effect, 0.1, 0.3, 0.5)
        because = "at least one group is not consistent with normality"

    p_value = float(tested.pvalue)
    difference = float(np.mean(weekend) - np.mean(weekday))
    return {
        "unit": "one calendar day of group spending per person",
        "n": {WEEKDAY: int(len(weekday)), WEEKEND: int(len(weekend))},
        "mean": {WEEKDAY: float(np.mean(weekday)), WEEKEND: float(np.mean(weekend))},
        "median": {WEEKDAY: float(np.median(weekday)), WEEKEND: float(np.median(weekend))},
        "sd": {WEEKDAY: float(np.std(weekday, ddof=1)),
               WEEKEND: float(np.std(weekend, ddof=1))},
        "assumptions": {
            "normality": checks,
            "equal_variance": {"test": "Levene (median)", "p_value": variance_p,
                               "equal": equal_variance},
            "independence": {
                "design": "one observation per calendar day",
                "note": "consecutive days come from the same participants, so they "
                        "may be correlated; results describe group patterns, not "
                        "individual causal effects",
            },
        },
        "test": test,
        "chosen_because": because,
        "statistic": float(tested.statistic),
        "p_value": p_value,
        "alpha": alpha,
        "significant": bool(p_value < alpha),
        "mean_difference": difference,
        "effect": {"name": effect_name, "value": effect,
                   "magnitude": effect_magnitude},
    }


def weekend_spending_test(frame, people, alpha=ALPHA):
    """Run the H2 test from the same frame used by Study Insights.

    ``frame`` needs ``tx_date`` and ``usd`` columns (see
    ``study_insights.group_expenses``); ``people`` is the number of users with
    expenses, used to turn group totals into a per-person daily average.
    """
    daily = daily_spending(frame, people)
    if daily.empty:
        raise ValueError("No spending days to test yet.")
    return compare_day_types(
        daily.loc[daily.day_type == WEEKDAY, "usd"],
        daily.loc[daily.day_type == WEEKEND, "usd"],
        alpha=alpha,
    )


def _p_text(p_value):
    if p_value is None:
        return "not available"
    return "< 0.001" if p_value < 0.001 else f"{p_value:.3f}"


def _p_phrase(p_value, label="p"):
    """'p = 0.240' or 'p < 0.001', never the misleading 'p = 0.000'."""
    text = _p_text(p_value)
    return f"{label} {text}" if text.startswith("<") else f"{label} = {text}"


def format_result(result):
    """Short, readable report of assumptions, test, p-value and effect size."""
    normal = result["assumptions"]["normality"]
    variance = result["assumptions"]["equal_variance"]
    rows = [
        "**H2: does weekend spending differ from weekday spending?**",
        f"- Unit: {result['unit']} ({result['n'][WEEKDAY]} weekdays, "
        f"{result['n'][WEEKEND]} weekend days).",
        f"- Shapiro-Wilk normality: weekday "
        f"{_p_phrase(normal[WEEKDAY]['p_value'])}, weekend "
        f"{_p_phrase(normal[WEEKEND]['p_value'])}.",
        f"- Levene equal-variance: {_p_phrase(variance['p_value'])}.",
        "- Independence: one observation per calendar day; consecutive days may be "
        "correlated, so this is a group-level description (limitation).",
        f"- Test used: {result['test']} ({result['chosen_because']}).",
        f"- Test statistic = {result['statistic']:.3f}; "
        f"{_p_phrase(result['p_value'], 'p-value')} (alpha = {result['alpha']:.2f}), "
        f"{'statistically significant' if result['significant'] else 'not statistically significant'}.",
        f"- Effect size: {result['effect']['name']} = {result['effect']['value']:.2f} "
        f"({result['effect']['magnitude']} effect).",
    ]
    difference = result["mean_difference"]
    if result["significant"]:
        direction = "higher" if difference > 0 else "lower"
        summary = (f"Weekend spending was **${abs(difference):,.2f} {direction}** than "
                   f"weekday spending on average.")
    else:
        summary = ("The data do not show a statistically significant weekday/weekend "
                   "difference at this sample size.")
    return "\n".join(rows + [f"- Result: {summary}"])
