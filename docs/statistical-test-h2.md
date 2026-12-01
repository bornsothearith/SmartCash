# H2: weekday vs weekend spending (SCG-45 / SC-33)

**Question:** does spending on weekend days differ from spending on weekdays?

The test lives in `smartcash/statistical_tests.py` and is shown in the app under
**Study Insights → Statistical test (H2: weekday vs weekend)**. It uses the same
group-level data as the weekday/weekend chart.

## Unit of analysis

One observation is **one calendar day of group spending per person**. Days with
no spending count as 0, so a person who records many small purchases does not
dominate the test just because they have more transactions. This is the same
number plotted in the Study Insights chart.

## Assumptions checked

1. **Normality** — Shapiro-Wilk test separately for the weekday and weekend days.
   A group is treated as consistent with normality when `p >= 0.05`.
2. **Equal variance** — Levene's test, median-centred so it is robust to skew.
3. **Independence** — reported as a limitation: calendar days from the same group
   are treated as independent observations of group-level habits. Individual
   transactions are not used, which avoids pseudo-replication at transaction level.

## Correct test (chosen from the checks)

| Assumption result | Test | Effect size |
| --- | --- | --- |
| Both normal, equal variances | Student's independent-samples t-test | Cohen's d |
| Both normal, unequal variances | Welch's t-test | Cohen's d |
| At least one group not normal | Mann-Whitney U test (two-sided) | Rank-biserial r |

A positive effect always means **weekend spending was higher**. Cohen's d is
described as negligible (<0.2), small (0.2–0.49), medium (0.5–0.79) or large
(≥0.8). Rank-biserial r uses 0.1, 0.3 and 0.5 as the equivalent cut-offs.

## Reported result

For each run the app reports:

- the Shapiro-Wilk p-values for both groups;
- the Levene p-value;
- the test used and why it was chosen;
- the test statistic and exact p-value (alpha = 0.05);
- the effect size and its magnitude;
- a one-sentence interpretation (significant or not, and the direction).

The result is descriptive, not causal. Weekends may differ because of income
timing, free time, activities, or which days volunteers chose to record.

## Run the checks

```
python -m pytest tests/test_statistical_tests.py
```

`scipy>=1.11` is in `requirements.txt` for the assumption tests and effect sizes.
