# Dashboard accuracy checks (SCG-55)

Every number below is compared with a **direct SQL query** in `tests/test_dashboard_accuracy.py`.
The tests run on SQLite and on PostgreSQL, on every push (GitHub Actions, SCG-69).

Test data: the 3-month demo set (USD, KHR and "pay $, get riel back" rows) for one user,
plus a second user whose rows must **never** be counted. Periods checked: last 30 days,
a full month (November 2026), and all 91 days.

| # | Number on screen | Where | App code | SQL it must match |
|---|---|---|---|---|
| 1 | Income | Overview KPI card | `analytics.period_metrics` | `SUM(usd) WHERE tx_type='income'` |
| 2 | Spending | Overview KPI card | `analytics.period_metrics` | `SUM(usd) WHERE tx_type='expense'` |
| 3 | Net cash flow | Overview KPI card | `analytics.period_metrics` | income − spending |
| 4 | Savings rate | Overview KPI card | `analytics.period_metrics` | (income − spending) / income × 100 |
| 5 | Spending per category (+ Other) | Overview "Spending by category" | `charts.top_categories_with_other` | `SUM(usd) GROUP BY category` |
| 6 | Weekly spending (every week) | Overview "Spending trend" | `charts.spending_trend` | `SUM(usd)` per Monday–Sunday week |
| 7 | Number of transactions | Transactions page | `transactions.filter_transactions` | `COUNT(*)` |

`usd` in the SQL = amount − change received, each converted with the NBC rate rule:
the rate of that day, else the latest earlier rate, else the first rate in the table.

## What the checks found and fixed
- **KPI cards used a fixed 4,100 KHR = $1** for days before the first NBC rate (15 Sep 2026),
  while the Transactions page and charts used the first real rate (4,053). For the 3-month
  period the Income card was $0.11 off. Fixed in `smartcash/analytics.py`: all pages now use
  the same rule.

## Result
All 7 numbers match the SQL in all 3 periods, on SQLite and PostgreSQL.
