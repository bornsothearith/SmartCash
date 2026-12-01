# Sprint 5 notes (SCG-22 Scrum events, SCG-23 risks and progress)

Sprint 5 is the **final sprint**. It ends on **2 December 2026**.
Parts marked **___** are filled in by the team at each meeting. Do not fill them afterwards
with guesses.

## 1. Sprint planning (SCG-168)
| Item | Value |
|---|---|
| Date / who was there | ___ |
| Sprint goal | Finish the product for the final presentation without breaking the live demo |
| Rules agreed | `main` must always work · full test suite before every commit · one story per commit, message starts with the Jira key · push after each story · Premium features only behind the Free/Premium switch · synthetic/demo data only · no invented results from people |

Planned stories, in order:

| Group | Stories |
|---|---|
| A. Quality and delivery | SCG-70 handoff docs, SCG-69 CI tests, SCG-55 dashboard accuracy |
| B. Product features | SCG-160 transfers, SCG-158 first-time setup, SCG-159 leave the study / delete my data, SCG-79 recurring transactions, SCG-65 forecast range, SCG-76 savings goals, SCG-77 monthly report |
| C. Analysis | SCG-40, SCG-41, SCG-46, SCG-48, SCG-58 to SCG-61, SCG-78, SCG-81 |
| D. Docs and research | SCG-13 survey, SCG-17 MVP requirements, SCG-63 Free vs Premium, SCG-67 + SCG-71 willingness-to-pay and usability test, SCG-22 / SCG-23 Scrum notes |
| E. Probably skipped | SCG-74, SCG-80 |

Who takes what: ___

## 2. Stand-ups and blockers (SCG-169)
Copy one block per stand-up. Keep each line short.

| Date | Person | Done since last time | Next | Blocker (or "none") |
|---|---|---|---|---|
| ___ | ___ | ___ | ___ | ___ |

Blocker log (open until fixed):

| # | Date found | Blocker | Owner | Fixed on / how |
|---|---|---|---|---|
| 1 | ___ | ___ | ___ | ___ |

## 3. Sprint review (SCG-170)
| Item | Value |
|---|---|
| Date / who was there | ___ |
| Shown in the demo (live app) | ___ |
| Accepted by the PO | ___ |
| Not finished, and why | ___ |
| Feedback from the review | ___ |

## 4. Retrospective (SCG-170)

### Retrospective (written by the Product Owner, 1 Dec 2026)

#### What went well
- We shipped a working live app (smartcash.streamlit.app) with real features:
  USD/KHR transactions, budgets, goals, forecast with range, recurring
  transactions, transfers, import with validation, and a Free/Premium demo.
- AI-assisted development let a small team move fast. 430 automated tests and
  GitHub Actions caught problems before they reached the live app.
- Every story had clear acceptance criteria, and Jira is now linked to GitHub,
  so each commit shows on its story.
- We re-planned honestly: when real participants became unrealistic, we
  switched to synthetic demo data and recorded the decision.

#### What didn't go well
- We started late and tried to cover four courses with one project, so the
  scope was too big. We split it on 17 Nov.
- We coded first and updated Jira later, so the burndown charts don't show
  real day-to-day progress.
- One sprint was closed early by mistake, and some stories were marked Done
  before they were really done.
- We skipped most stand-ups and team ceremonies; work was mostly
  "prompt and push".

#### What we'll do differently next time
- Update Jira every day as work happens, not at the end.
- Keep one project to one clear scope and smaller sprints.
- Decide early whether real users are needed, and plan the time for it.
- Hold short check-ins even when an AI writes most of the code, so the whole
  team understands the product.

## 5. Risk register (SCG-171)
**Final register: [`docs/risk-register.md`](risk-register.md).** The draft below was the starting point.

**Draft from the code and docs (1 Dec). The team checks each line, changes the scores and adds
risks at the next meeting.** Likelihood (L) and impact (I): 1 = low, 3 = high.

| # | Risk | L | I | What we do | Owner | Status |
|---|---|---|---|---|---|---|
| R1 | A push breaks the live demo just before the presentation | 2 | 3 | CI runs every test on SQLite and PostgreSQL; new tables are created in Neon before the code is pushed; no pushes during the demo | ___ | Open |
| R2 | Two people add a migration with the same number | 2 | 2 | Pull `main` before adding a migration; check `migrations/` before pushing | ___ | Open |
| R3 | Neon free plan sleeps or reaches its limit during the demo | 1 | 3 | Open the app 5 minutes before; local SQLite copy as backup | ___ | Open |
| R4 | Not enough real people for survey, usability test and willingness-to-pay | 3 | 2 | Templates ready (`docs/survey-problem-validation.md`, `docs/usability-test.md`); report honestly how many people took part | ___ | Open |
| R5 | Consent form not signed, so no real diary data in the findings | 3 | 2 | Findings use synthetic data only and say so (see HANDOFF "Decisions to know") | ___ | Open |
| R6 | Secrets in git history | 2 | 3 | Database password was reset; never commit `.streamlit/secrets.toml` (see HANDOFF "Security notes") | ___ | Open |
| R7 | Exchange rates stop at 1 Dec (added by hand) | 2 | 1 | Older rate is used and shown; add new rates to `data/exchange_rates.csv` | ___ | Open |
| R8 | Login is lost on page reload | 3 | 1 | Known bug, explained in the demo; fix in next version | ___ | Accepted |

## 6. Burndown and velocity (SCG-172, SCG-173)
These pictures come from Jira, so a team member with board access saves them:
1. Jira → board 36 → **Reports → Burndown chart** → pick each sprint (1 to 5) → screenshot.
   Save as `docs/sprint-charts/burndown-sprint-N.png`.
2. **Reports → Velocity chart** → screenshot (all sprints on one picture).
   Save as `docs/sprint-charts/velocity.png` and add it to the final report.
3. Do this **after** the last stories are moved to Done, so the charts are complete.

| Picture | Saved? |
|---|---|
| burndown-sprint-1 … 5 | ___ |
| velocity | ___ |
