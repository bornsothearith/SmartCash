# H1: spending after payday (SCG-47 / SC-35)

**Question:** do people spend more right after income arrives so that the app can warn them?

The test lives in `smartcash/statistical_tests.py` (with diary window preparation in
`smartcash/study_insights.py`) and is shown in the app under
**Study insights → Statistical test (H1: spending after payday)**.

## Full diary data (after Week 6)

- By default `payday_spending_test(conn)` uses **real diary rows only**
  (`is_demo = 0`, excluding demo/synthetic transactions).
- It checks that the diary span covers at least **42 calendar days (6 full weeks)**
  before reporting the study result, and removes likely typing-mistake expense
  outliers using `smartcash/outliers.py`.
- Inside the app, when fewer than 42 days of non-demo diary data are present, the
  study test explains why it is waiting and offers an optional, clearly labelled
  demo-data preview checkbox.

## Unit of analysis and payday window

One observation is **one person-day of spending**:

- For each participant with recorded income, every calendar day from their first
  to last transaction is included (days with no expenses count as `0` USD).
- A day is labelled **Post-payday** if it falls **0–2 days** (`window_days = 3`,
  i.e. payday itself and the following two days) after that participant's most
  recent recorded income transaction, and **Other days** otherwise.
- No usernames, raw `user_id` values, or notes leave `smartcash/study_insights.py`.

## Assumptions checked and test selection

1. **Normality** — Shapiro-Wilk test separately for `Other days` and `Post-payday`
   (`p >= 0.05` is treated as consistent with normality).
2. **Equal variance** — Levene's test, median-centred so it is robust to skew.
3. **Independence** — reported as a limitation: consecutive person-days from the
   same participants may be correlated; results describe group habits to inform
   warnings rather than individual causal effects.

The hypothesis is **one-sided** (`alternative="greater"`, testing whether
post-payday spending exceeds other days):

| Assumption result | Test | Effect size |
| --- | --- | --- |
| Both normal, equal variances | Student's independent-samples t-test (one-sided) | Cohen's d |
| Both normal, unequal variances | Welch's t-test (one-sided) | Cohen's d |
| At least one group not normal | Mann-Whitney U test (one-sided) | Rank-biserial r |

A positive effect always means **post-payday spending was higher**. Cohen's d uses
negligible (<0.2), small (0.2–0.49), medium (0.5–0.79), large (≥0.8); rank-biserial
r uses 0.1, 0.3, and 0.5 as cut-offs.

## Reported result and warning interpretation

For each run the app reports:

- diary span, participant count, and income event count;
- post-payday and other-days means and medians (USD/day);
- Shapiro-Wilk and Levene p-values plus the independence limitation;
- the selected test, test statistic, one-sided p-value (`alpha = 0.05`), and
  effect size with magnitude;
- whether the evidence supports showing a post-payday spending warning (`should_warn`).

## Run the checks

```
python -m pytest tests/test_statistical_tests.py
python -m scripts.demo_payday_test
```
