"""SCG-158 First-time setup: each user's defaults (main currency, favourite categories).

The setup has 3 steps and can be skipped. Choices are saved per user and used as the
defaults in the Add transaction form. Skipping saves the normal defaults (USD, all categories).
"""
from smartcash.validation import CURRENCIES, EXPENSE_CATEGORIES

DEFAULT_CURRENCY = "USD"


def get(conn, user_id):
    row = conn.execute("SELECT default_currency, favourite_categories, setup_done "
                       "FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def needs_setup(conn, user_id):
    """True until the user finished OR skipped the first-time setup."""
    row = get(conn, user_id)
    return row is None or not row["setup_done"]


def defaults(conn, user_id):
    """{'currency': 'USD'|'KHR', 'categories': [favourites]} (normal defaults if none saved)."""
    row = get(conn, user_id)
    if not row:
        return {"currency": DEFAULT_CURRENCY, "categories": []}
    favs = [c for c in (row["favourite_categories"] or "").split("|") if c in EXPENSE_CATEGORIES]
    currency = row["default_currency"] if row["default_currency"] in CURRENCIES else DEFAULT_CURRENCY
    return {"currency": currency, "categories": favs}


def save(conn, user_id, currency, categories, done=True):
    if currency not in CURRENCIES:
        raise ValueError("Currency must be USD or KHR.")
    favs = [c for c in categories if c in EXPENSE_CATEGORIES]
    conn.execute(
        "INSERT INTO user_settings (user_id, default_currency, favourite_categories, setup_done)"
        " VALUES (?, ?, ?, ?) ON CONFLICT (user_id) DO UPDATE SET"
        " default_currency = excluded.default_currency,"
        " favourite_categories = excluded.favourite_categories, setup_done = excluded.setup_done",
        (user_id, currency, "|".join(favs), int(done)))
    conn.commit()


def skip(conn, user_id):
    """Skipping = keep the normal defaults and never ask again."""
    save(conn, user_id, DEFAULT_CURRENCY, [], done=True)


def ordered_categories(favourites):
    """Favourites first (in the order chosen), then every other category."""
    return list(favourites) + [c for c in EXPENSE_CATEGORIES if c not in favourites]
