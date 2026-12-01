# SmartCash handoff notes

What the next team (or the next sprint) needs to know. Keep it short and current.

## Current plan (1 December 2026)
- **No real study participants.** The presentation and all demos use **demo / synthetic data only**.
- The consent feature (SCG-24) stays in the app as built (version, time, withdraw).
  The consent form is `docs/consent-form.md`. No more consent or pilot work is planned.
- Demo and synthetic rows are marked `is_demo = 1` and are **never** used for findings (SCG-29).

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

## Technical debt
- **`app.py` is one large file (~900 lines).** Split it into one module per page (`pages/`).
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

## Next-version features
- **Real participants** for the study: recruit, consent in the app, then show Study Insights.
- **Real Premium payments** (SCG-74), only through a payment provider's sandbox first.
- **Campus plan dashboard** (SCG-80) for student groups.
- **Weekly diary reminders** (SCG-27).
- **Automatic exchange-rate updates** and **remember-me login**.
- Remaining Sprint 5 items that did not fit before the deadline are listed in the sprint report.

## How to make the PDF of this file (for the LMS)
`python scripts/make_handoff_pdf.py` writes `docs/HANDOFF.pdf` (needs `pip install markdown`
and Google Chrome or Microsoft Edge installed).

## Security notes
- `databse.txt` (a local database password) and `data/Jira.csv` (Jira export with team names
  and ids) were removed in SCG-68 and are blocked by `.gitignore`. They are **still in git
  history**: the owner of that local database password should change it.
- The Neon password lives only in `.streamlit/secrets.toml` (laptop) and Streamlit Cloud Secrets.
