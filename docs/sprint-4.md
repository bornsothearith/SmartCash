# Sprint 4 acceptance summary

## Jira issue mapping

- **SCG-29 — Synthetic test data:** labelled synthetic transactions for safe testing.
- **SCG-24 — Consent form and privacy plan:** permission is collected inside SmartCash.
- **SCG-37 — Validation rules:** Pandera validates required fields, dates, positive
  amounts, USD/KHR and categories. Internal backlog ID: SC-25.
- **SCG-38 — Rejected rows log:** rejected records stay out of the clean table, display
  their reasons and can be downloaded as CSV. Internal backlog ID: SC-26.
- **SCG-25 — Spending diary form:** the diary fields and website permission flow.
  Internal backlog ID: SC-13.
- **SCG-39 — Duplicate-safe imports:** fingerprints prevent the same transaction from
  being loaded twice. Internal backlog ID: SC-27.
- **SCG-43 — Explore data and descriptive stats:** synthetic-only mean, median, IQR,
  category shares and charts. Internal backlog ID: SC-31.
- **SCG-50 — KPI cards:** period income, spending, net cash flow and savings rate.
  Internal backlog ID: SC-38.
- **SCG-51 — Spending trend chart:** weekly spending and four-week moving average.
  Internal backlog ID: SC-39.
- **SCG-52 — Spending by category chart:** fixed colours and top seven plus Other.
  Internal backlog ID: SC-40.
- **SCG-161 — Milestone 3:** sprint review demonstration and submission.

## SCG-24 and SCG-25 revised consent flow

Consent is collected inside SmartCash, not in a separate permission form. Before the
Import Diary upload is shown, the volunteer must explicitly agree to the study notice.
The decision is saved with a policy version and timestamp. A volunteer can withdraw on
the same page, which immediately locks future uploads.

The diary fields remain date, income/expense type, amount, USD/KHR, category, payment
method and optional note. The notice tells volunteers not to enter names, bank details,
account numbers, phone numbers or passwords.

The three-person, under-one-minute pilot is a real human activity. Automated tests can
verify the flow and validation, but the team must still run and document that pilot
before marking that acceptance item complete.
