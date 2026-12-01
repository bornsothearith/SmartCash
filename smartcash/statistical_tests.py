"""Statistical hypothesis tests for SmartCash study insights.

H1 (SCG-47 / SC-35): spending right after payday vs other days.
    Question: do people spend more right after income arrives so the app can warn them?
    Uses full real diary data (after Week 6, >= 42 days) across participants.
    One observation is one person-day of spending (days with no spending = 0).

H2 (SCG-45 / SC-33): weekday vs weekend spending.
    Question: does spending on weekend days differ from spending on weekdays?
    One observation is one calendar day of group spending per person.

Assumptions are checked before a test is chosen:
* Shapiro-Wilk tests whether each group is consistent with a normal distribution.
* Levene's test (median-centred, so it is robust to skew) checks equal variances.

Decision rule
-------------
* both groups normal + equal variances -> Student's independent-samples t-test
* both groups normal + unequal variances -> Welch's t-test
* either group not normal -> Mann-Whitney U test

Effect size is Cohen's d for a t-test and the rank-biserial correlation for the
Mann-Whitney test. A positive effect always means the comparison group
(Weekend for H2; Post-payday for H1) was higher.
"""
from __future__ import annotations

import numpy as np
from scipy import stats

from smartcash import study_insights as study

MIN_DAYS_PER_GROUP = 3
ALPHA = 0.05
WEEKDAY = "Weekday"
WEEKEND = "Weekend"
POST_PAYDAY = study.POST_PAYDAY
OTHER_DAYS = study.OTHER_DAYS
POST_PAYDAY_DAYS = study.POST_PAYDAY_WINDOW_DAYS
FULL_DIARY_DAYS = study.FULL_DIARY_MIN_DAYS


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


def _cohen_d(baseline, comparison):
    """Standardised mean difference (comparison - baseline) using the pooled SD."""
    n1, n2 = len(baseline), len(comparison)
    pooled_variance = (((n1 - 1) * np.var(baseline, ddof=1)
                        + (n2 - 1) * np.var(comparison, ddof=1))
                       / (n1 + n2 - 2))
    if pooled_variance <= 0:
        return 0.0
    return float((np.mean(comparison) - np.mean(baseline)) / np.sqrt(pooled_variance))


def _normality(values, alpha):
    """Shapiro-Wilk result for one group; constant data cannot be normal."""
    if len(values) < 3 or np.ptp(values) == 0:
        return {"test": "Shapiro-Wilk", "p_value": None, "normal": False,
                "note": "too few days or no variation"}
    p_value = float(stats.shapiro(values).pvalue)
    return {"test": "Shapiro-Wilk", "p_value": p_value,
            "normal": p_value >= alpha, "note": ""}


def _compare_two_groups(
    baseline,
    comparison,
    *,
    baseline_label,
    comparison_label,
    unit,
    independence_note,
    alternative="two-sided",
    alpha=ALPHA,
    group_noun="days",
):
    """Check assumptions, pick a parametric/non-parametric test, and report effect size."""
    baseline = np.asarray(list(baseline), dtype=float)
    comparison = np.asarray(list(comparison), dtype=float)
    if len(baseline) < MIN_DAYS_PER_GROUP or len(comparison) < MIN_DAYS_PER_GROUP:
        raise ValueError(
            f"Need at least {MIN_DAYS_PER_GROUP} {baseline_label.lower()} {group_noun} and "
            f"{MIN_DAYS_PER_GROUP} {comparison_label.lower()} {group_noun} for the test "
            f"(got {len(baseline)} and {len(comparison)})."
        )

    checks = {
        baseline_label: _normality(baseline, alpha),
        comparison_label: _normality(comparison, alpha),
    }
    normal_both = all(item["normal"] for item in checks.values())

    if np.ptp(baseline) == 0 and np.ptp(comparison) == 0:
        equal_variance = None
        variance_p = None
    else:
        variance_p = float(stats.levene(baseline, comparison, center="median").pvalue)
        equal_variance = variance_p >= alpha

    if normal_both:
        if equal_variance is False:
            test = "Welch's t-test"
            tested = stats.ttest_ind(comparison, baseline, equal_var=False, alternative=alternative)
        else:
            test = "Student's t-test"
            tested = stats.ttest_ind(comparison, baseline, equal_var=True, alternative=alternative)
        effect_name = "Cohen's d"
        effect = _cohen_d(baseline, comparison)
        effect_magnitude = _magnitude(effect, 0.2, 0.5, 0.8)
        because = ("both groups are consistent with normality and "
                   + ("variances are similar" if equal_variance
                      else "variances differ, so Welch's correction is used"))
    else:
        test = "Mann-Whitney U test"
        tested = stats.mannwhitneyu(comparison, baseline, alternative=alternative, method="auto")
        # U counts comparison values above baseline values -> positive r = comparison is higher.
        effect = float(2 * tested.statistic / (len(comparison) * len(baseline)) - 1)
        effect_name = "Rank-biserial r"
        effect_magnitude = _magnitude(effect, 0.1, 0.3, 0.5)
        because = "at least one group is not consistent with normality"

    p_value = float(tested.pvalue)
    difference = float(np.mean(comparison) - np.mean(baseline))
    return {
        "unit": unit,
        "n": {baseline_label: int(len(baseline)), comparison_label: int(len(comparison))},
        "mean": {baseline_label: float(np.mean(baseline)), comparison_label: float(np.mean(comparison))},
        "median": {baseline_label: float(np.median(baseline)), comparison_label: float(np.median(comparison))},
        "sd": {baseline_label: float(np.std(baseline, ddof=1)),
               comparison_label: float(np.std(comparison, ddof=1))},
        "assumptions": {
            "normality": checks,
            "equal_variance": {"test": "Levene (median)", "p_value": variance_p,
                               "equal": equal_variance},
            "independence": {
                "design": f"one observation per {unit.split(' (')[0].removeprefix('one ')}",
                "note": independence_note,
            },
        },
        "test": test,
        "alternative": alternative,
        "chosen_because": because,
        "statistic": float(tested.statistic),
        "p_value": p_value,
        "alpha": alpha,
        "significant": bool(p_value < alpha),
        "mean_difference": difference,
        "effect": {"name": effect_name, "value": effect,
                   "magnitude": effect_magnitude},
    }


def compare_day_types(weekday, weekend, alpha=ALPHA):
    """Compare two independent groups of daily spending for H2 and report everything.

    Parameters are plain sequences of USD values (one value per calendar day).
    Returns a dictionary designed to be displayed or tested.
    """
    return _compare_two_groups(
        weekday,
        weekend,
        baseline_label=WEEKDAY,
        comparison_label=WEEKEND,
        unit="one calendar day of group spending per person",
        independence_note=(
            "consecutive days come from the same participants, so they "
            "may be correlated; results describe group patterns, not "
            "individual causal effects"
        ),
        alternative="two-sided",
        alpha=alpha,
        group_noun="days",
    )


def weekend_spending_test(frame, people, alpha=ALPHA):
    """Run the H2 test from the same frame used by Study Insights.

    ``frame`` needs ``tx_date`` and ``usd`` columns (see
    ``study_insights.group_expenses``); ``people`` is the number of users with
    expenses, used to turn group totals into a per-person daily average.
    """
    daily = study.daily_spending(frame, people)
    if daily.empty:
        raise ValueError("No spending days to test yet.")
    return compare_day_types(
        daily.loc[daily.day_type == WEEKDAY, "usd"],
        daily.loc[daily.day_type == WEEKEND, "usd"],
        alpha=alpha,
    )


def compare_payday_windows(other_days, post_payday, alpha=ALPHA, window_days=POST_PAYDAY_DAYS):
    """Compare non-payday vs post-payday person-day spending for H1 (one-sided: post > other)."""
    result = _compare_two_groups(
        other_days,
        post_payday,
        baseline_label=OTHER_DAYS,
        comparison_label=POST_PAYDAY,
        unit=f"one person-day of spending (post-payday = 0-{window_days - 1} days after income)",
        independence_note=(
            "consecutive person-days come from the same participants, so they may be "
            "correlated; results describe group habits to guide payday warnings, not "
            "individual causal effects"
        ),
        alternative="greater",
        alpha=alpha,
        group_noun="person-days",
    )
    result["window_days"] = int(window_days)
    result["should_warn"] = bool(result["significant"] and result["mean_difference"] > 0)
    return result


def payday_spending_from_frame(
    frame,
    *,
    window_days=POST_PAYDAY_DAYS,
    min_days=FULL_DIARY_DAYS,
    alpha=ALPHA,
):
    """Run the H1 payday test from a diary frame after enforcing the Week-6 span check."""
    if frame.empty:
        raise ValueError("No diary transactions recorded yet.")
    dates = [study._parse_date(d) for d in frame.tx_date]
    first_day, last_day = min(dates), max(dates)
    span_days = (last_day - first_day).days + 1
    if span_days < min_days:
        raise ValueError(
            f"Full diary data after Week 6 requires at least {min_days} days of diary "
            f"records (got {span_days} days)."
        )
    daily = study.payday_daily_spending(frame, window_days=window_days)
    if daily.empty:
        raise ValueError(
            "Need at least one participant with recorded income to test spending after payday."
        )
    result = compare_payday_windows(
        daily.loc[daily.window == OTHER_DAYS, "usd"],
        daily.loc[daily.window == POST_PAYDAY, "usd"],
        alpha=alpha,
        window_days=window_days,
    )
    result["diary_summary"] = {
        "days": span_days,
        "start": first_day.isoformat(),
        "end": last_day.isoformat(),
        "participants": int(daily.participant.nunique()),
        "income_events": int((frame.tx_type == "income").sum()),
    }
    return result


def payday_spending_test(
    conn,
    *,
    window_days=POST_PAYDAY_DAYS,
    min_days=FULL_DIARY_DAYS,
    include_demo=False,
    alpha=ALPHA,
):
    """Run the H1 post-payday spending test from full diary data in the database."""
    frame, _ = study.group_diary_transactions(conn, include_demo=include_demo)
    if frame.empty:
        raise ValueError(
            "No real diary transactions recorded yet (excluding demo rows)."
            if not include_demo else "No transactions recorded yet."
        )
    result = payday_spending_from_frame(
        frame,
        window_days=window_days,
        min_days=min_days,
        alpha=alpha,
    )
    result["diary_summary"]["include_demo"] = bool(include_demo)
    return result


def _p_text(p_value):
    if p_value is None:
        return "not available"
    return "< 0.001" if p_value < 0.001 else f"{p_value:.3f}"


def _p_phrase(p_value, label="p"):
    """'p = 0.240' or 'p < 0.001', never the misleading 'p = 0.000'."""
    text = _p_text(p_value)
    return f"{label} {text}" if text.startswith("<") else f"{label} = {text}"


def _assumption_and_stat_lines(result, baseline_label, comparison_label, *, unit_line):
    normal = result["assumptions"]["normality"]
    variance = result["assumptions"]["equal_variance"]
    alt_note = "one-sided: post-payday > other days" if result.get("alternative") == "greater" else "two-sided"
    return [
        unit_line,
        f"- Shapiro-Wilk normality: {baseline_label.lower()} "
        f"{_p_phrase(normal[baseline_label]['p_value'])}, {comparison_label.lower()} "
        f"{_p_phrase(normal[comparison_label]['p_value'])}.",
        f"- Levene equal-variance: {_p_phrase(variance['p_value'])}.",
        f"- Independence: {result['assumptions']['independence']['design']}; "
        f"{result['assumptions']['independence']['note']}.",
        f"- Test used: {result['test']} ({alt_note}; {result['chosen_because']}).",
        f"- Test statistic = {result['statistic']:.3f}; "
        f"{_p_phrase(result['p_value'], 'p-value')} (alpha = {result['alpha']:.2f}), "
        f"{'statistically significant' if result['significant'] else 'not statistically significant'}.",
        f"- Effect size: {result['effect']['name']} = {result['effect']['value']:.2f} "
        f"({result['effect']['magnitude']} effect).",
    ]


def format_result(result):
    """Short, readable report of assumptions, test, p-value and effect size for H2."""
    rows = [
        "**H2: does weekend spending differ from weekday spending?**",
        *_assumption_and_stat_lines(
            result,
            WEEKDAY,
            WEEKEND,
            unit_line=(f"- Unit: {result['unit']} ({result['n'][WEEKDAY]} weekdays, "
                       f"{result['n'][WEEKEND]} weekend days)."),
        ),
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


def format_payday_result(result):
    """Short, readable report of H1 post-payday test, effect size and warning interpretation."""
    rows = ["**H1: do people spend more right after income arrives?**"]
    diary = result.get("diary_summary")
    if diary:
        source = "diary + demo preview" if diary.get("include_demo") else "full real diary data"
        rows.append(
            f"- Data: {source} covering {diary['days']} days "
            f"({diary['start']} to {diary['end']}), {diary['participants']} "
            f"participant(s), {diary['income_events']} income event(s)."
        )
    unit_line = (
        f"- Unit: {result['unit']} ({result['n'][POST_PAYDAY]} post-payday, "
        f"{result['n'][OTHER_DAYS]} other person-days)."
    )
    rows.extend(_assumption_and_stat_lines(result, OTHER_DAYS, POST_PAYDAY, unit_line=unit_line))
    rows.append(
        f"- Group averages: post-payday mean {result['mean'][POST_PAYDAY]:,.2f} USD/day "
        f"(median {result['median'][POST_PAYDAY]:,.2f} USD) vs other days mean "
        f"{result['mean'][OTHER_DAYS]:,.2f} USD/day "
        f"(median {result['median'][OTHER_DAYS]:,.2f} USD)."
    )
    difference = result["mean_difference"]
    if result["should_warn"]:
        summary = (
            f"People spent **${difference:,.2f}/day more** in the "
            f"{result['window_days']} days after income arrived "
            f"({result['effect']['magnitude']} effect). "
            "This supports showing a post-payday spending warning right after income arrives."
        )
    elif difference > 0:
        summary = (
            f"Post-payday days averaged ${difference:,.2f}/day higher, but the "
            "difference is not statistically significant at alpha = "
            f"{result['alpha']:.2f}; evidence does not support an automatic payday warning yet."
        )
    else:
        summary = (
            "People did not spend more right after income arrived "
            f"(post-payday days averaged ${abs(difference):,.2f}/day lower than other days); "
            "evidence does not support an automatic payday warning."
        )
    return "\n".join(rows + [f"- Result: {summary}"])
