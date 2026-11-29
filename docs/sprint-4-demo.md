# SCG-161 Milestone 3 demo plan

## Five-minute live demo

1. **Opening (20 seconds):** SmartCash now validates diary data, prevents duplicate
   imports and shows the first dashboard analytics.
2. **Consent and import (60 seconds):** Show the website permission gate, import a
   synthetic CSV, then show read, accepted, duplicate and rejected counts.
3. **Data quality (45 seconds):** Show a rejected row with its reason and download the
   rejection CSV. Import the same file again and show that zero new rows are added.
4. **Dashboard (90 seconds):** Choose a period and show income, spending, net cash flow,
   savings rate, previous-period changes, the weekly Plotly trend and category chart.
5. **Analysis (45 seconds):** Open the SCG-43 notebook and explain mean, median, IQR and
   category shares. State clearly that the results are synthetic.
6. **Story breakdown (40 seconds):** Explain SCG-30 Add income as form fields,
   validation, database save, transaction-list display, KPI inclusion and tests.

## Suggested speaking assignments

| Part | Speaker |
| --- | --- |
| Opening and consent | Assign team member |
| Import and data quality | Assign team member |
| Dashboard | Assign team member |
| Notebook and SCG-30 breakdown | Assign team member |

## Persona, journey and gap-analysis evidence

- **Volunteer:** needs a diary entry flow under one minute and clear privacy information.
- **Student user:** needs USD/KHR transactions and understandable spending feedback.
- **Data team:** needs validated, duplicate-safe records and documented rejection reasons.
- **Journey:** consent, record/export, import, validation, correction, dashboard insight.
- **Known gaps:** the real three-person pilot is pending; withdrawing consent currently
  blocks future uploads but deleting previously contributed data is a separate backlog item.

## Before the session

- [ ] Deploy the latest commit and open the working Streamlit URL.
- [ ] Load synthetic demo data only.
- [ ] Assign every speaking part.
- [ ] Rehearse once and keep the demonstration under five minutes.
- [ ] Complete and document the real-person pilot separately.
