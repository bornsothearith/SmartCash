# SmartCash

Track what students spend in US dollars (USD) and Cambodian riel (KHR).

**Sprint 1**
- **SCG-31 Add expense**: date, amount, USD or KHR, category, payment method, note. Every field is checked before saving.
- **SCG-33 View and filter transactions**: filter by dates, categories and type; shows count and USD total.

**Sprint 2**
- **SCG-68 Keep data private**: see "Data & privacy" below.
- **SCG-28 USD/KHR exchange-rate table**: see "Exchange rates" below.
- **SCG-21 Diagrams**: [architecture](docs/architecture.md) and [database ERD](docs/erd.md).
- **New look** (from [docs/design/smartcash-ui-design.pdf](docs/design/smartcash-ui-design.pdf)):
  sidebar menu, coloured cards, USD shown next to every KHR amount.

**Backlog, built early**
- **SCG-75 User accounts**: sign up, log in, log out. Each user only sees their own data.

**Sprint 3**
- **SCG-30 Add income**: record allowance, part-time work, scholarship, gifts, or other income in USD or KHR.
- **SCG-32 Edit or delete transactions**: update or remove only the signed-in user's transactions, with delete confirmation.
- **SCG-34 Dual currency**: preserve the original amount and currency while showing USD equivalents using the transaction-date rate.
- **SCG-35 PostgreSQL-ready storage**: set `DATABASE_URL` to use PostgreSQL; local development continues to use SQLite when it is absent.
- **SCG-36 Diary CSV import**: import standard diary columns, skip duplicates, and report rejected rows.

## Definition of Done (SCG-83)
A work item is **Done** only when:
- Another team member has reviewed the code, and it's merged on GitHub
- It works with real or test data, and the tests pass
- The documentation is updated
- It was shown at the sprint review, and the Product Owner accepted it

Checklist version: [docs/definition-of-done.md](docs/definition-of-done.md).

## Run it
```
pip install -r requirements.txt
streamlit run app.py
```
Then click **Sign up** and make an account (use a nickname, not your real name).

## Sprint 4: clean imports and spending analytics

- **SCG-29:** Labelled synthetic transactions support safe tests and exploration.
- **SCG-24 / SCG-25:** Study permission is collected inside the Import Diary page;
  the upload stays locked until the volunteer agrees and permission can be withdrawn.
- **SCG-37:** Pandera checks required fields, dates, finite positive amounts,
  currencies, categories, transaction types and payment methods. Invalid rows
  remain in private raw storage, not the clean transaction table.
- **SCG-38:** Imports report read, accepted, duplicate and rejected counts.
  Rejection history includes original values and reasons and can be downloaded
  as CSV. The database retains it across app restarts; exports are private data.
- **SCG-39:** A database-enforced SHA-256 key prevents repeat imports, including
  concurrent uploads. Keys include user, date, normalized amount, currency,
  category and note, plus type and payment method to distinguish otherwise
  identical transactions. Each raw row and clean write commit together.
  Keys remain after editing/deleting an imported transaction, so re-uploading
  the original file does not silently restore it.
- **SCG-43:** Synthetic-data exploration is separate from real study findings.
- **SCG-50/51/52:** Overview contains period KPIs, weekly spending trends and
  category comparisons. All monetary analytics use USD equivalents.
- **SCG-161:** The sprint review demonstration/submission remains a team delivery task.
- **SCG-45 (SC-33):** Weekday vs weekend spending is tested in
  `smartcash/statistical_tests.py`. Shapiro-Wilk and Levene checks choose between
  Student's t, Welch's t and Mann-Whitney U; the app reports the p-value and Cohen's
  d or rank-biserial effect size under **Study Insights**. Method:
  [docs/statistical-test-h2.md](docs/statistical-test-h2.md).
- **SCG-47 (SC-35):** Post-payday spending (H1) is tested in
  `smartcash/statistical_tests.py` using full real diary data (after Week 6, ≥42 days).
  It compares person-day spending 0–2 days after income against other days, checks
  assumptions, reports the one-sided test, effect size, and whether the data support
  post-payday spending warnings under **Study Insights**. Method:
  [docs/statistical-test-h1.md](docs/statistical-test-h1.md).

Install the updated requirements before restarting the app. Startup adds the
`diary_import_keys` table without deleting existing transactions. Existing
transactions are also checked when their file is imported for the first time
after this upgrade. Identical legitimate purchases with all key fields equal
are indistinguishable: use distinct notes when recording these purchases.

Sprint 4 does not complete the separate SCG-35 hosted PostgreSQL/star-schema
deployment. A live PostgreSQL connection must still be checked in that environment.

## Test it
```
pip install pytest
python -m pytest tests
```

## Folders
```
app.py                  the Streamlit app (screens only, starts here)
smartcash/              all the logic
  config.py             file paths + secrets (SCG-68)
  database/connection.py picks PostgreSQL (DATABASE_URL set) or local SQLite
  database/postgres.py  PostgreSQL adapter + migration runner (SCG-35)
  auth.py               sign up, log in, password hashing (SCG-75)
  transactions.py       add, check and filter transactions (SCG-31, SCG-33)
  rates.py              daily USD/KHR rates (SCG-28)
  synthetic.py          fake test data (SCG-29)
  ui/theme.py            colours, cards and table (UI design)
  validation/            transaction and CSV validation rules
  diary_import.py        CSV diary import and duplicate detection
migrations/             PostgreSQL tables, one numbered .sql file per change (SCG-35)
scripts/                copy_sqlite_to_postgres.py (move local data to PostgreSQL)
data/
  exchange_rates.csv    NBC official rates (public, on GitHub)
  smartcash.db          the database (NOT on GitHub)
  synthetic/, real/     data files (NOT on GitHub)
docs/                   diagrams, design PDF
tests/                  one test file per story
.streamlit/config.toml  theme colours
```

## Accounts and passwords (SCG-75)
- **Passwords are never saved.** We save a **scrypt hash** with a random salt
  (built into Python, no extra library). Even we can't read your password.
- Wrong username and wrong password show the **same** message, so nobody can
  find out which usernames exist.
- **5 wrong passwords → account locked for 5 minutes.**
- Password rules: at least 8 characters, with a letter and a number, not the same as the username.
- Only a username is stored. **No real name, email or phone number.**
- Every transaction has a `user_id`. All reads and deletes filter by it, so
  users can't see each other's data.
- Log out clears everything from the session. Reloading the page also logs you out
  (Streamlit keeps the login only while the page is open).

## Fake test data (SCG-29)
```
python -m smartcash.synthetic          # writes data/synthetic/sample.csv
```
- Normal rows: expenses + income in USD and KHR.
- Messy rows: broken on purpose (the `problem` column says how) to test validation. Includes duplicates.
- Every row has `source = synthetic`. **Never use it for findings.**

## Data & privacy (SCG-68)
- **Real diary data never goes on GitHub.** Keep it in `data/real/` on your own computer only.
- `.gitignore` blocks: `data/real/`, `data/synthetic/`, `*.db`, `.env`, `.streamlit/secrets.toml`.
- **Secrets** (for example the database password) are never written in the code.
  Read them with `config.get_secret("DB_PASSWORD")`. It looks in:
  1. an environment variable, then
  2. `.streamlit/secrets.toml` (local) or the **Secrets** box on Streamlit Cloud.
- No names, phone numbers or account numbers in any file, test or screenshot.
- Before you push, run `git status` and check that no data or secret file is listed.

## Exchange rates (SCG-28)
- **Source:** National Bank of Cambodia (NBC) official exchange rate,
  https://www.nbc.gov.kh/english/economic_research/exchange_rate.php
- File: `data/exchange_rates.csv` with `date, khr_per_usd, source`. Public data, OK on GitHub.
- NBC only publishes on working days. Missing days (weekends, holidays) use the
  **last earlier rate** and are flagged `is_filled = 1` in the `exchange_rates` table.
- `rates.rate_for(day)`: exact day, else most recent earlier day (`filled=True`), else `None`
  if the day is before the first date in the file.
- The app shows the rate it used, e.g. "4,067 KHR = $1".
- **To add new days:** open the NBC page, pick the date, and add one line per day to the CSV.
  The table reloads when the app starts.

## Diagrams (SCG-21)
- [System architecture](docs/architecture.md)
- [Database ERD](docs/erd.md)

GitHub draws these Mermaid diagrams automatically.

## PostgreSQL database (SCG-35)
The live app keeps its data in a free hosted **PostgreSQL** database (Neon), so
accounts and transactions **survive app restarts**. Without a database URL the
app uses the local SQLite file `data/smartcash.db` (development and tests).

**Where the connection string lives (never in the code, never on GitHub):**
- Local: `.streamlit/secrets.toml` (copy `.streamlit/secrets.toml.example`).
- Streamlit Cloud: **Manage app → Settings → Secrets**, same line:
  `DATABASE_URL = "postgresql://...?sslmode=require"`

**Tables:** created by `migrations/001_core_tables.sql` and `002_diary_import.sql`.
Each file runs **once**, in number order, when the app starts; the table
`schema_migrations` remembers which ones ran. To change the database later, add a
NEW file (`003_budgets.sql`, ...). Never edit a file that already ran.
- Money is `NUMERIC` (exact), dates are `DATE`, and every table with user data has `user_id`.
- Usernames are unique ignoring upper/lower case.

**Copy your current local data into PostgreSQL** (accounts, transactions, imports):
```
python -m scripts.copy_sqlite_to_postgres          # dry run: shows counts only
python -m scripts.copy_sqlite_to_postgres --yes    # really copy (only into an empty database)
```

**Test against PostgreSQL** (uses a throwaway database that each test wipes, NEVER Neon):
```
set SMARTCASH_TEST_PG_URL=postgresql://USER@localhost:PORT/EMPTY_TEST_DB
python -m pytest tests/test_postgres.py
```
Without that variable these tests are skipped.

## Diary CSV import (SCG-36)
Upload a UTF-8 CSV in **Import diary**. Review the column mapping before importing.
Standard headers map directly: `tx_date, tx_type, amount, currency, category, payment_method`.
Optional fields: `note, is_demo, source`. Google Form headings `Date` or `Transaction date`,
`Transaction type`, `Amount`, `Currency`, `Category`, `Paid with` or `Payment method`,
and `Notes` are recognized automatically. Map other question headings manually.
Select ISO (`%Y-%m-%d`), day/month/year, or month/day/year explicitly; ambiguous dates
are never guessed. Use the app's category/payment choices and expense/income types.

Each parsed row is stored in private `diary_raw` with a batch ID, owner, original JSON,
row number, status, and rejection reason. Even ignored columns remain in raw storage:
exclude personal identifiers and bank details before uploading. Valid rows also enter
`transactions`; duplicates are recorded but not inserted twice. The UI reports rows read,
imported, duplicated, and rejected. Missing headers prevent import; malformed CSV can
stop a partially completed import. Re-uploading skips existing matching transactions.

Synthetic examples: `tests/fixtures/diary_standard.csv` and
`tests/fixtures/diary_google_form.csv`. No real participant records are included.
The minimal raw table is created on app startup on SQLite and PostgreSQL; the full
analytics schema and hosted deployment remain separate SCG-35 work.
- Open **Import diary** after logging in.
- Required columns: `tx_date, tx_type, amount, currency, category, payment_method`.
- Optional columns: `note, is_demo, source`.
- Duplicate rows for the same user are skipped. Invalid rows appear in the rejected-row report.

## Notes
- Live app: hosted PostgreSQL (see "PostgreSQL database"). Local: SQLite file `data/smartcash.db`.
- If `DATABASE_URL` is missing on Streamlit Cloud, the app falls back to SQLite there, and that
  file is **reset on every restart**. Check the Secrets box if accounts start disappearing.
- "Demo data" in the sidebar adds fake income and expenses to **your own** account only.
- Deploy: push to GitHub, then create an app on share.streamlit.io pointing to `app.py`.

## After every push to main (deploy checklist)
1. Run `python -m pytest tests` **before** pushing. All tests must pass.
2. Push. Streamlit Cloud updates the live app in about a minute.
3. If you changed any file inside `smartcash/`, open the live app → **Manage app → ⋮ → Reboot app**.
   (Streamlit can keep old copies of those files in memory. `smartcash/freshness.py` tries to
   reload them by itself, but rebooting is the sure way.)
4. Click through the live app: log in, Add demo data, Transactions → Edit → Save, Delete,
   Overview, Budgets, Forecast, Import diary.
5. If you see a red error, open **Manage app → Logs** for the full message.

With PostgreSQL set up, a reboot keeps all accounts and transactions.
