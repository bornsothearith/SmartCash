# SmartCash architecture (final, Sprint 5)

Matches the code on `main` (1 December 2026). Update it when a module or table is added.

```mermaid
flowchart LR
    user([Student in browser])
    gh["GitHub repo<br/>main branch"]
    ci["GitHub Actions<br/>pytest on every push / PR"]

    subgraph cloud["Streamlit Community Cloud"]
        app["app.py<br/>screens: log in, Overview, Transactions, Add / Edit,<br/>Import diary, Budgets, Forecast, Plans<br/>(Study Insights hidden)"]
        secrets[["Secrets<br/>DATABASE_URL"]]
    end

    subgraph pkg["smartcash/ package"]
        fresh["freshness.py<br/>reload code after push"]
        auth["auth.py<br/>sign up, log in, hashing"]
        tx["transactions.py<br/>add, edit, delete, filter,<br/>demo data, change"]
        imp["diary_import.py<br/>CSV import, duplicates,<br/>rejected-rows log"]
        val["validation/<br/>pandera + field rules"]
        consent["consent.py<br/>version, time, withdraw"]
        ana["analytics.py<br/>KPI cards, periods"]
        bud["budgets.py<br/>budgets + alerts"]
        plans["plans.py<br/>Free / Premium demo"]
        summ["summaries.py<br/>weekly / monthly views"]
        stats["statistical_tests.py<br/>outliers.py<br/>study_insights.py"]
        rates["rates.py<br/>daily NBC rate"]
        ui["ui/theme.py + ui/charts.py<br/>look and charts"]
        db["database/connection.py<br/>PostgreSQL or SQLite"]
        pgad["database/postgres.py<br/>adapter + migrations"]
        config["config.py<br/>paths + secrets"]
    end

    neon[("Neon PostgreSQL<br/>live data, survives restarts")]
    migr["migrations/001-006 *.sql<br/>run once, in order"]
    sqlite[("data/smartcash.db<br/>SQLite: local + tests<br/>(not on GitHub)")]
    csv["data/exchange_rates.csv<br/>NBC rates to 1 Dec 2026"]
    nb["notebooks/<br/>SCG-43, SCG-44<br/>(synthetic data)"]

    user --> app
    app --> fresh
    app --> auth & tx & imp & consent & ana & bud & plans & stats & ui
    imp --> val & tx
    tx --> val & rates
    ana --> rates
    bud --> tx
    summ --> db
    stats --> tx
    auth & tx & imp & consent & ana & bud --> db
    db --> config
    config -. reads .-> secrets
    db -- "DATABASE_URL set" --> pgad --> neon
    migr --> pgad
    db -- "no DATABASE_URL" --> sqlite
    csv --> rates
    nb --> stats
    gh -- "auto deploy on push" --> cloud
    gh --> ci
```

**How data moves**
- The student logs in; `auth.py` checks the scrypt password hash. Passwords are never saved.
- `app.py` never writes SQL. It calls the `smartcash/` modules; every query is filtered by `user_id`.
- `database/connection.py` uses **PostgreSQL (Neon)** when `DATABASE_URL` is set (live app), else local SQLite.
  On PostgreSQL the first start runs any new `migrations/*.sql` file and loads the exchange rates.
- Imports go: CSV → `diary_raw` (every row, with status) → validation → `transactions` (good rows only).
  A SHA-256 key per row in `diary_import_keys` stops double imports.
- Money is shown in USD using the NBC rate of each transaction's day (`rates.py`).
- Demo and synthetic rows have `is_demo = 1` and are never used for findings.
- A push to `main` deploys to Streamlit Cloud and runs the tests on GitHub Actions.

**Database tables:** see [erd.md](erd.md) (users, transactions, exchange_rates, diary_raw,
diary_import_keys, diary_consents, budgets, plus summary views from migration 006).
