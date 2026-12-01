# SmartCash risk register (SCG-171)

Final register for the project (1 December 2026). Every risk below **really happened or
was really faced**. The source column says where it is recorded. Likelihood (L) and
impact (I): 1 = low, 3 = high, judged by the team at the end of Sprint 5.

| # | Risk | L | I | Mitigation | Status | Source |
|---|---|---|---|---|---|---|
| R1 | **Late Jira setup / Jira updated after coding.** The board did not show real day-to-day progress, so burndown charts are not reliable. | 3 | 2 | Every commit starts with its Jira key and Jira is linked to GitHub, so each commit shows on its story. Next time: update Jira daily. | Happened; lesson recorded | Retrospective (`docs/sprint-5.md`) |
| R2 | **Scope too big** (one project for four courses, started late). | 3 | 3 | Scope split on 17 Nov; 17 stories moved to the backlog on 1 Dec and listed as next-version features. | Mitigated | Retrospective; `docs/HANDOFF.md` "Recommended next-version features" |
| R3 | **No real study participants.** Real diary data was not realistic in the time left. | 3 | 3 | Scope change 1 Dec: demo / synthetic data only, marked `is_demo = 1`, notes start with "Demo:", a banner says "Demo data", and it is never used for findings. Study Insights page hidden. | Accepted (decision recorded) | `docs/HANDOFF.md` "Current plan" and "Decisions to know" |
| R4 | **Free Jira plan limits.** The team works on Jira's free plan. | 2 | 1 | Use only the features the free plan has (board, sprints, reports); save burndown/velocity screenshots by hand for the report. | Accepted | Named by the PO (details are not recorded in the repo) |
| R5 | **Deadline pressure.** 47 of the 74 commits in the repo are from the last day (1 Dec). | 3 | 3 | Small commits, one story each; the full test suite before every commit; CI on every push; "skip if it takes over 45 minutes" rule in Sprint 5. | Happened; managed | `git log` dates |
| R6 | **Stories marked Done too early / a sprint closed early by mistake.** Example: SCG-78 is Done in Jira but not built; the Plans page shows it as "Coming soon". | 2 | 2 | Final audit checks each Done story against its acceptance criteria; the app and handoff notes say honestly what is not built. | Partly mitigated | Retrospective; `smartcash/plans.py` |
| R7 | **A push breaks the live demo.** Teammates pushed in parallel on the last days. | 2 | 3 | Rebase before every push; CI runs every test on SQLite and PostgreSQL; new tables are created in Neon before the code that uses them is pushed. | Mitigated (CI green) | `.github/workflows/tests.yml` |
| R8 | **Two people add a migration with the same number.** It happened once in Sprint 5: savings goals took 007 first, so transfers was renumbered before it was pushed. | 2 | 2 | Pull `main` before adding a migration; rebase showed the clash; transfers became 008. | Mitigated | `migrations/` (007_savings_goals, 008_transfers) |
| R9 | **Secrets in git history.** A local database password and a Jira export were committed early on. | 2 | 3 | Files removed and blocked by `.gitignore` (SCG-68); the Neon password was reset and lives only in Streamlit secrets. Old history still contains the files. | Partly mitigated | `docs/HANDOFF.md` "Security notes" |
| R10 | **Skipped stand-ups and team ceremonies** ("prompt and push"), so not everyone knows the whole product. | 3 | 2 | Handoff notes, architecture doc and this register; next time hold short check-ins. | Happened; lesson recorded | Retrospective |
