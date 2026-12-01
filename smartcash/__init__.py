"""SmartCash: track student spending in USD and KHR.

Modules
- config        paths and secrets (SCG-68)
- db            SQLite connection and table definitions
- auth          sign up, log in, password hashing (SCG-75)
- transactions  add, check and filter transactions (SCG-31, SCG-33)
- rates         daily USD/KHR exchange rates (SCG-28)
- synthetic     fake test data (SCG-29)
- study_insights  group-level charts and diary payday windows (SCG-54, SCG-47)
- statistical_tests  H1 payday & H2 weekday/weekend hypothesis tests (SCG-47 / SC-35, SCG-45 / SC-33)
- theme         look and feel of the app
"""
