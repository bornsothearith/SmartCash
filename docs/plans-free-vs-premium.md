# SCG-63 Free vs Premium plans

SmartCash has two plans. In the app the plan is a **demo switch** in the sidebar
("Premium demo"). There are **no real payments**. The rules live in one place in the code:
`smartcash/plans.py`. The Plans page in the app shows the same table.
A test (`tests/test_plans_doc.py`) checks that this file and the code list the same features.

## Features for each plan (SCG-219)
| Feature | Free | Premium | Jira | Built |
|---|---|---|---|---|
| Transactions, import and dashboard | Yes | Yes | SCG-31/33/53 | Yes |
| Monthly category budgets | Up to 3 a month | No limit | SCG-56 | Yes |
| Next-week forecast and its accuracy | Yes | Yes | SCG-62 | Yes |
| Forecast likely range | Locked | Yes | SCG-65 | Yes |
| Overspending alerts (80% and 100%) | Locked | Yes | SCG-66 | Yes |
| Savings goals | Locked | Yes | SCG-76 | Yes |
| Monthly PDF/CSV reports | Locked | Yes | SCG-77 | Yes |
| Forecast by category | Locked | Yes | SCG-78 | Not yet ("coming soon") |

Always free, in both plans: transfers between own accounts, recurring transactions,
first-time setup, CSV export and "delete all my data". Privacy features are never paid.

## Plan limits (SCG-220 — the team must agree)
| Limit | Free | Premium | Where in the code |
|---|---|---|---|
| Budgets per month | 3 | No limit | `plans.FREE_BUDGET_LIMIT` |
| Forecast range | Hidden (locked card, no shading on the chart) | Shown | `app.forecast_page` |
| Price | $0 | Not set (willingness-to-pay check, SCG-67) | — |

Agreed by the team on: ___ (date) · Present: ___ · Changes asked: ___

## Why this split
- Free must be useful alone: anyone can track, see the dashboard and get a forecast.
- Premium adds "more planning" features (range, alerts, goals, reports, more budgets).
- If the team changes a limit, change `smartcash/plans.py` and this table together.
