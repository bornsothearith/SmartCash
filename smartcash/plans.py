"""SCG-64 Free / Premium plans, switched with a demo toggle (no real payments).

One place that says what each plan gets, so pages can lock Premium features
in Free mode and the Plans page can list them.
"""
FREE, PREMIUM = "Free", "Premium"

FREE_BUDGET_LIMIT = 3

# (feature, what Free gets, what Premium gets, Jira ticket, built yet?)
FEATURES = [
    ("Transactions, import and dashboard", "Yes", "Yes", "SCG-31/33/53", True),
    ("Monthly category budgets", f"Up to {FREE_BUDGET_LIMIT} a month", "No limit", "SCG-56", True),
    ("Next-week forecast and its accuracy", "Yes", "Yes", "SCG-62", True),
    ("Forecast likely range", "Locked", "Yes", "SCG-65", True),
    ("Overspending alerts (80% and 100%)", "Locked", "Yes", "SCG-66", False),
    ("Savings goals", "Locked", "Yes", "SCG-76", False),
    ("Monthly PDF/CSV reports", "Locked", "Yes", "SCG-77", False),
    ("Forecast by category", "Locked", "Yes", "SCG-78", False),
]


def budget_limit(plan):
    """How many budgets a month this plan allows; None means no limit."""
    return None if plan == PREMIUM else FREE_BUDGET_LIMIT


def feature_rows(plan):
    """Rows for the Plans page table, with a lock on Premium-only features in Free mode."""
    rows = []
    for feature, free, premium, ticket, built in FEATURES:
        premium_only = free == "Locked"
        if plan == FREE and premium_only:
            yours = "🔒 Premium"
        else:
            yours = premium if plan == PREMIUM else free
            if premium_only and not built:
                yours += " (coming soon)"
        rows.append({"Feature": feature, "Free": free, "Premium": premium,
                     "Your plan": yours, "Ticket": ticket})
    return rows
