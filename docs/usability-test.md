# SCG-71 Usability test + SCG-67 Willingness-to-pay check (script)

**Status:** script, survey and results sheet are ready. **No sessions run yet. No results.**
The team runs one session per person (at least **8 people**), types the answers into
`docs/usability-results.csv`, then runs the scoring script. Never type guessed answers.

Both checks run in the **same 15-minute session**: tasks → SUS survey → willingness-to-pay.

## Before each session
- Use the live app: https://smartcash.streamlit.app (or a local copy).
- Make a **test account** for the person (e.g. `ut_p01`). They must not use real money data.
- Say: *"We are testing the app, not you. Think out loud. You can stop at any time. We write
  down only whether each task worked, the survey numbers and your comments — no names."*
- One team member reads the tasks, one writes. Do not help unless the person is stuck for
  2 minutes (then the task counts as **not completed**).

## Tasks (write 1 = done without help, 0 = not done or needed help)
| # | Task to read out | Done when |
|---|---|---|
| T1 | "Sign up with the test username I give you. Then finish or skip the setup." | Overview page is shown |
| T2 | "You took a tuk-tuk for 5,000 riel, paid in cash. Add it." | Row is in Transactions: 5,000 KHR, Transport, Cash |
| T3 | "Press *Add demo data*. How much did you spend on Food this month?" | Says the correct number from Overview |
| T4 | "Set a budget of $30 for Groceries for this month." | Budget is on the Budgets page |
| T5 | "How much will you probably spend next week?" | Says the forecast number |
| T6 | "Delete the tuk-tuk ride you added." | Row is gone |
| T7 | "Your phone bill is $5 every month. Add it so it repeats." | Rule shows under "Your recurring entries" |

## SUS survey (after the tasks)
Standard System Usability Scale (Brooke, 1996). Each item: 1 = strongly disagree … 5 = strongly agree.

1. I think that I would like to use this app frequently.
2. I found the app unnecessarily complex.
3. I thought the app was easy to use.
4. I think that I would need the support of a technical person to be able to use this app.
5. I found the various functions in this app were well integrated.
6. I thought there was too much inconsistency in this app.
7. I would imagine that most people would learn to use this app very quickly.
8. I found the app very cumbersome to use.
9. I felt very confident using the app.
10. I needed to learn a lot of things before I could get going with this app.

Score per person: odd items (score − 1), even items (5 − score), add them, × 2.5 → 0 to 100.
68 is the usual "average" line.

## Willingness-to-pay question (SCG-228)
Turn on the **Premium demo** switch and show the Plans page, then ask:

> **WTP-1.** "Premium adds the forecast range, overspending alerts, savings goals, monthly
> PDF/CSV reports and unlimited budgets. Would you pay **$1 a month** for Premium?"
> *(Yes / Maybe / No)*
>
> **WTP-2.** "What is the most you would pay per month, in USD? (0 is fine)"

($1 is the price the team tests; change it here before the first session if the team agrees
another price, and use the same price for everyone.)

## Results sheet
`docs/usability-results-template.csv` → copy to `docs/usability-results.csv` and add one row
per person:

| Column | Meaning |
|---|---|
| participant | P01, P02, … (no names) |
| date | YYYY-MM-DD |
| t1 … t7 | 1 = done without help, 0 = not done |
| sus1 … sus10 | 1 to 5 |
| wtp | yes / maybe / no |
| wtp_max_usd | number, e.g. 0.5 |
| comments | short notes, no personal data |

## Scoring (SCG-239 and SCG-230)
```
python scripts/score_usability.py docs/usability-results.csv
```
It prints: number of people, % done for each task and overall, SUS for each person and the
average, and the % who said **yes** to WTP-1 (plus maybe / no) and the median WTP-2.
It refuses to run on the empty template or on rows with missing or out-of-range values.

## Report (fill after the sessions)
| Item | Value |
|---|---|
| Dates | ___ |
| People tested | ___ (target 8+) |
| Task completion (overall) | ___ % |
| Hardest task and why | ___ |
| SUS average | ___ (68 = average) |
| WTP-1: yes / maybe / no | ___ % / ___ % / ___ % |
| WTP-2 median | $___ |
| Top 3 problems seen | 1. ___ 2. ___ 3. ___ |
| What we will change | ___ |
