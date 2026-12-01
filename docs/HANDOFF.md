# SmartCash handoff notes

What the next team (or the next sprint) needs to know. Keep it short and current.

## Current plan (1 December 2026)
- **No real study participants.** The presentation and all demos use **demo / synthetic data only**.
- The consent feature (SCG-24) stays in the app as built (version, time, withdraw).
  The consent form is `docs/consent-form.md`. No more consent or pilot work is planned.
- Demo and synthetic rows are marked `is_demo = 1` and are **never** used for findings (SCG-29).

## What is built and live (1 December 2026)
Live at https://smartcash.streamlit.app (PostgreSQL on Neon). 433 automated tests, CI on every push.
- **Money tracking:** sign up / log in, first-time setup (SCG-158), expenses and income in USD or
  KHR with the daily NBC rate, pay-USD-get-KHR change (SCG-157), edit / delete, filters, CSV export,
  transfers between own accounts that never count as spending (SCG-160), recurring weekly / monthly
  entries (SCG-79), diary CSV import with validation and duplicate protection.
- **Dashboard:** Overview KPIs, weekly trend and category charts from the weekly / monthly summary
  views (SCG-42), numbers checked against direct SQL (SCG-55).
- **Budgets and forecast:** monthly budgets (Free: 3 a month), next-week forecast with accuracy.
- **Premium (demo switch, no payments):** forecast likely range (SCG-65), overspending alerts at
  80% / 100% (SCG-66), savings goals (SCG-76), monthly PDF / CSV report (SCG-77), unlimited budgets.
- **Privacy:** in-app consent, "Leave the study and delete my data" with CSV export (SCG-159).
- **Analysis:** outliers (SCG-44), H1 payday and H2 weekday/weekend tests (SCG-47, SCG-45) and the
  final analysis notebook (SCG-49), all on synthetic data.
- **Risks:** see `docs/risk-register.md` (SCG-171).

## Decisions to know
- **Scope change (1 Dec 2026):** we dropped real participants, so the Google Form, response sheet
  and 3-person pilot were replaced by the in-app diary flow and synthetic demo data. Closed as part
  of that decision (SCG-25 and subtasks SCG-93, SCG-94, SCG-95, SCG-96; noted in Jira comments).
- **Consent form not signed by the lecturer:** consent form written (`docs/consent-form.md`) and
  shown in the app with the deletion date. Lecturer signature not collected because real
  participants were dropped (SCG-24, same scope change). The in-app consent stays ready for a
  real study.
- **Exchange rates** (`data/exchange_rates.csv`) are filled up to **1 December 2026**. After that
  date the app uses the last rate and marks it "(from 01 Dec)". Add new NBC rates the same way
  (one line per published day) if the app is used later.

## Future features (built, but hidden)

### Study Insights page (SCG-54)
- **Status:** hidden from the menu. The code is kept and tested.
- **Why hidden:** it shows group findings. With no real participants, and fake data
  never allowed in findings (SCG-29), the page would always be empty.
- **Where:** `study_insights_page()` in `app.py`, `smartcash/study_insights.py`,
  `charts.payday_curve_chart`, `charts.weekday_weekend_chart`, `charts.category_share_chart`.
- **How to show it again:** set the environment variable `SMARTCASH_SHOW_STUDY_INSIGHTS=1`
  (locally, or in Streamlit Cloud **Settings → Secrets** as an environment variable), or change
  `SHOW_STUDY_INSIGHTS` at the top of `app.py`.
- **Before turning it on:** recruit real volunteers who agreed in the app (SCG-24), and check that
  the minimum group size rule protects privacy.

## Known bugs (small, not fixed yet)
1. **Rejected-rows history refreshes one step late.** On *Import diary*, the "Rejected rows
   history" (and its CSV download) is built before the new import runs, so new rejected rows
   appear there only after the next page refresh. The table shown right after the import is
   already correct.
2. **Notebook uses a fixed rate.** `smartcash/descriptive_stats.py` converts KHR at a fixed
   4,100 KHR = $1. The app uses the daily NBC rate (SCG-28). OK for synthetic exploration only;
   switch to `rates.rate_used(day)` before using real data.
3. **Login is lost on page reload.** Streamlit keeps the session only while the tab is open.
4. **Recurring entries are added only when the app is opened** (SCG-79). There is no background
   job, so a rule's entries for days nobody opened the app appear at the next login (no duplicates).
5. **One test is flaky on SQLite:** `test_concurrent_imports_add_one_record` failed once in a full
   local run (passes alone, 30 of 30). Likely two imports at the same moment get "database is
   locked" on SQLite. The live app uses PostgreSQL. Fix idea: start the import with `BEGIN IMMEDIATE`.
6. **Report net can differ by 1 cent** from income minus spending shown above it, because each
   number is rounded on its own (e.g. $9.47 - $63.80 shown as -$54.32).

## Technical debt
- **`app.py` is one large file (~1,300 lines).** Split it into one module per page (`pages/`).
- **The schema is written twice:** `migrations/*.sql` (PostgreSQL) and the SQLite `CREATE TABLE`
  text in `smartcash/database/connection.py`. Keep them in sync, or run the same migrations on SQLite.
- **Exchange rates are added by hand** (`data/exchange_rates.csv`). NBC blocks scripts, so a
  scheduled import needs another source or an official API.
- **Summary views fall back to 4,100 KHR = $1** when no rate exists before a date (migration 006).
- **One PostgreSQL connection per browser session**, no pool. Fine for ~100 users on the free plan;
  use the Neon pooled URL or a pool for more.
- **`smartcash/freshness.py`** (reload code after a push) is tested locally but was never proven on
  Streamlit Cloud: still reboot the app after pushes that change `smartcash/` or `migrations/`.
- **Old demo rows** created before 1 Dec (no "Demo:" note) still exist in Neon for some accounts.
  "Remove demo data" deletes them.
- **Secrets in git history** (see Security notes).

## Recommended next-version features
These 17 stories were moved out of Sprint 5 to the backlog (1 Dec 2026). They are the
recommended starting point for the next version. "State today" says what is already in the code.

| Story | What | State today |
|---|---|---|
| SCG-27 | Weekly diary reminders and checks | Not started |
| SCG-40 | Totals reconciliation check | Not started (SCG-55 already checks 7 dashboard numbers against SQL) |
| SCG-41 | One-command pipeline run | Not started |
| SCG-46 | Test: food share by living situation (H3) | Not started; needs real participants |
| SCG-48 | Test: cash vs digital spending (H4) | Not started; needs real participants |
| SCG-58 | Forecast features | Not started |
| SCG-59 | Baseline forecasts | Partly: the app uses a 4-week average with an accuracy check (SCG-62) |
| SCG-60 | ML forecast models | Not started |
| SCG-61 | Fair model evaluation | Not started |
| SCG-71 | Usability test | Script, SUS survey and scoring script ready (`docs/usability-test.md`); no sessions run |
| SCG-72 | Fix issues from testing | Not started; depends on SCG-71 |
| SCG-74 | In-app payments for Premium | Not started; use a payment provider's sandbox first |
| SCG-76 | Premium: savings goals | Built and live behind the Premium switch |
| SCG-77 | Premium: monthly reports | Built and live behind the Premium switch (PDF/CSV) |
| SCG-78 | Premium: forecast by category | Not built; the Plans page shows it as "Coming soon" |
| SCG-80 | Campus plan dashboard | Not started |
| SCG-81 | Model monitoring | Not started; depends on SCG-60 |

Not done (research and reporting, still To Do in Jira):
- **SCG-13 Validate the problem with users:** survey questions ready (`docs/survey-problem-validation.md`);
  no answers collected.
- **SCG-67 Willingness-to-pay check:** question ready in `docs/usability-test.md`; nobody asked yet.
- **SCG-73 Final report and presentation:** not done in Jira at the time of writing.

Also recommended:
- **Real participants** for the study: recruit, consent in the app, then show Study Insights.
- **Automatic exchange-rate updates** and **remember-me login**.

## How to make the PDF of this file (for the LMS)
`python scripts/make_handoff_pdf.py` writes `docs/HANDOFF.pdf` (needs `pip install markdown`
and Google Chrome or Microsoft Edge installed).

## Security notes
- `databse.txt` (a local database password) and `data/Jira.csv` (Jira export with team names
  and ids) were removed in SCG-68 and are blocked by `.gitignore`. They are **still in git
  history**: the owner of that local database password should change it.
- The Neon password lives only in `.streamlit/secrets.toml` (laptop) and Streamlit Cloud Secrets.
