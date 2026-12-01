"""Transaction operations for income, expenses, editing, and deletion.

Every function takes a user_id, so a user only ever reads or changes
their own rows (SCG-75).
"""
import random
from dataclasses import dataclass
from datetime import date, timedelta

from smartcash import rates
from smartcash.validation import (
    CURRENCIES,
    EXPENSE_CATEGORIES,
    INCOME_CATEGORIES,
    PAYMENT_METHODS,
    validate_transaction,
    validate_expense,
)


@dataclass
class Expense:
    tx_date: date
    amount: float
    currency: str
    category: str
    payment_method: str
    note: str = ""


@dataclass
class Transaction:
    tx_date: date
    tx_type: str
    amount: float
    currency: str
    category: str
    payment_method: str
    note: str = ""
    # SCG-157: change received back, e.g. pay $2.00 and get 2,000 KHR back.
    change_amount: float = 0.0
    change_currency: str = ""


def _change(transaction):
    """(amount, currency) to store; (0, None) when there is no change."""
    amount = float(getattr(transaction, "change_amount", 0) or 0)
    return (amount, transaction.change_currency) if amount else (0.0, None)


def add_transaction(conn, user_id, transaction: Transaction, is_demo=False, *, commit=True):
    """Save an income or expense transaction for one user."""
    if not user_id:
        raise ValueError("You must be logged in.")
    errors = validate_transaction(transaction)
    if errors:
        raise ValueError(" ".join(errors))
    cur = conn.execute(
        "INSERT INTO transactions (user_id, tx_date, tx_type, amount, currency, category,"
        " payment_method, note, is_demo, change_amount, change_currency)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
        (user_id, transaction.tx_date.isoformat(), transaction.tx_type,
         float(transaction.amount), transaction.currency, transaction.category,
         transaction.payment_method, transaction.note.strip(), int(is_demo),
         *_change(transaction)),
    )
    new_transaction = cur.fetchone()
    if commit:
        conn.commit()
    return (new_transaction["id"] if hasattr(new_transaction, "keys")
            else new_transaction[0])


def add_expense(conn, user_id, e: Expense, is_demo=False):
    return add_transaction(conn, user_id, Transaction(
        e.tx_date, "expense", e.amount, e.currency, e.category,
        e.payment_method, e.note), is_demo=is_demo)


def update_transaction(conn, user_id, transaction_id, transaction: Transaction):
    """Update one transaction, restricted to its owner."""
    if not user_id:
        raise ValueError("You must be logged in.")
    errors = validate_transaction(transaction)
    if errors:
        raise ValueError(" ".join(errors))
    cur = conn.execute(
        "UPDATE transactions SET tx_date = ?, tx_type = ?, amount = ?, currency = ?,"
        " category = ?, payment_method = ?, note = ?, change_amount = ?, change_currency = ?"
        " WHERE id = ? AND user_id = ?",
        (transaction.tx_date.isoformat(), transaction.tx_type, float(transaction.amount),
         transaction.currency, transaction.category, transaction.payment_method,
         transaction.note.strip(), *_change(transaction), transaction_id, user_id),
    )
    conn.commit()
    if cur.rowcount != 1:
        raise ValueError("Transaction was not found.")


def delete_transaction(conn, user_id, transaction_id):
    """Delete one transaction, restricted to its owner."""
    if not user_id:
        raise ValueError("You must be logged in.")
    cur = conn.execute("DELETE FROM transactions WHERE id = ? AND user_id = ?",
                       (transaction_id, user_id))
    conn.commit()
    if cur.rowcount != 1:
        raise ValueError("Transaction was not found.")


def to_usd(amount, currency, tx_date=None):
    """Convert to USD with the official rate of the transaction's day (SCG-28)."""
    if currency == "USD":
        return amount
    if isinstance(tx_date, str):
        tx_date = date.fromisoformat(tx_date)
    return amount / rates.rate_used(tx_date).khr_per_usd


def spent_usd(row):
    """SCG-157: USD value of a saved row = paid - change, each at that day's rate."""
    paid = to_usd(float(row["amount"]), row["currency"], row["tx_date"])
    change = float(row.get("change_amount") or 0)
    if change:
        paid -= to_usd(change, row["change_currency"], row["tx_date"])
    return paid


def _plain_money(amount, currency):
    return f"${amount:,.2f}" if currency == "USD" else f"{amount:,.0f} KHR"


def amount_text(row):
    """'2.00 USD', or with change: 'Paid $2.00, change 2,000 KHR = $1.51'."""
    change = float(row.get("change_amount") or 0)
    if not change:
        return (f"{float(row['amount']):,.2f} USD" if row["currency"] == "USD"
                else f"{float(row['amount']):,.0f} KHR")
    return (f"Paid {_plain_money(float(row['amount']), row['currency'])}, change "
            f"{_plain_money(change, row['change_currency'])} = ${spent_usd(row):,.2f}")


def filter_transactions(conn, user_id, start=None, end=None, categories=None, tx_types=None):
    """Return this user's matching rows, newest first. Empty/None filters mean 'all'."""
    sql = "SELECT * FROM transactions WHERE user_id = ?"
    params = [user_id]
    if start:
        sql += " AND tx_date >= ?"
        params.append(start.isoformat())
    if end:
        sql += " AND tx_date <= ?"
        params.append(end.isoformat())
    if categories:
        sql += f" AND category IN ({','.join('?' * len(categories))})"
        params += list(categories)
    if tx_types:
        sql += f" AND tx_type IN ({','.join('?' * len(tx_types))})"
        params += list(tx_types)
    sql += " ORDER BY tx_date DESC, id DESC"
    return [dict(r) for r in conn.execute(sql, params)]


def load_demo_data(conn, user_id, n=30, seed=7, days=28, today=None):
    """Add clearly fake expenses so the list and filters can be demoed."""
    rng = random.Random(seed)
    today = today or date.today()
    for _ in range(n):
        cur = rng.choice(CURRENCIES)
        amt = (rng.choice([1.5, 2.25, 3, 4.5, 8, 12]) if cur == "USD"
               else rng.choice([2000, 5000, 8000, 12000, 20000]))
        add_expense(conn, user_id, Expense(
            tx_date=today - timedelta(days=rng.randint(0, days - 1)),
            amount=amt, currency=cur,
            category=rng.choice(EXPENSE_CATEGORIES),
            payment_method=rng.choice(PAYMENT_METHODS),
            note="demo",
        ), is_demo=True)
    return n


# ---------------- Presentation demo data: 3 months of realistic student life ----------------
DEMO_BUTTON = "Add demo data (3 months)"
DEMO_MONTHS_DAYS = 91          # 13 full weeks


def _riel(rng, low, high):
    """A realistic riel price: a whole multiple of 500."""
    return rng.randrange(low, high + 1, 500)


def presentation_demo_rows(today=None, seed=2026, days=DEMO_MONTHS_DAYS):
    """Build (not save) 3 months of realistic, clearly fake student transactions.

    Every note starts with "Demo:". Returns a list of Transaction objects, oldest first.
    The same day + seed always gives the same data.
    """
    rng = random.Random(seed)
    today = today or date.today()
    rows = []

    def add(day, kind, amount, currency, category, paid_with, note, change=0.0, change_cur=""):
        rows.append(Transaction(day, kind, amount, currency, category, paid_with,
                                f"Demo: {note}", change, change_cur))

    for back in range(days - 1, -1, -1):
        day = today - timedelta(days=back)
        weekday = day.weekday()                       # 0 = Monday ... 6 = Sunday
        weekend = weekday >= 5

        # ---- income ----
        if weekday == 0:
            add(day, "income", 45, "USD", "Allowance", "Cash", "weekly allowance from family")
        if weekday in (1, 3, 5) and rng.random() < 0.85:
            if rng.random() < 0.5:
                add(day, "income", rng.choice([8, 10]), "USD", "Part-time job",
                    "Mobile banking / QR", "café shift")
            else:
                add(day, "income", _riel(rng, 32000, 40000), "KHR", "Part-time job", "Cash",
                    "tutoring shift")
        if back == 40:
            add(day, "income", 100, "USD", "Scholarship", "Mobile banking / QR",
                "scholarship payment")
        if back in (60, 12):
            add(day, "income", _riel(rng, 20000, 40000), "KHR", "Gift", "Cash", "gift from relative")

        # ---- spending ----
        if rng.random() < 0.6:
            add(day, "expense", _riel(rng, 6000, 10000), "KHR", "Food & drinks", "Cash",
                "breakfast noodles")
        if rng.random() < 0.08:                       # pay in dollars, get riel back
            add(day, "expense", 5, "USD", "Food & drinks", "Cash", "lunch, paid $5",
                change=_riel(rng, 6000, 10000), change_cur="KHR")
        elif rng.random() < 0.9:
            if rng.random() < 0.5:
                add(day, "expense", rng.choice([2.0, 2.5, 3.0]), "USD", "Food & drinks", "Cash",
                    "lunch near campus")
            else:
                add(day, "expense", _riel(rng, 8000, 12000), "KHR", "Food & drinks",
                    "Mobile banking / QR", "rice and drink")
        if not weekend and rng.random() < 0.7:
            add(day, "expense", _riel(rng, 4000, 8000), "KHR", "Transport",
                rng.choice(["Cash", "Mobile banking / QR"]), "tuk-tuk to campus")
        if weekday == 6:
            add(day, "expense", rng.choice([8.0, 10.0, 12.0, 15.0]), "USD", "Groceries",
                "Mobile banking / QR", "weekly groceries")
        if day.day == 1:
            add(day, "expense", 50, "USD", "Rent & utilities", "Mobile banking / QR", "dorm rent")
            add(day, "expense", 5, "USD", "Phone & internet", "Mobile banking / QR", "phone top-up")
        if day.day == 5:
            add(day, "expense", _riel(rng, 24000, 36000), "KHR", "Rent & utilities", "Cash",
                "electricity bill")
        if day.day in (10, 24):
            add(day, "expense", rng.choice([2.0, 3.0, 6.0]), "USD", "Education", "Cash",
                "printing and books")
        if day.day in (15, 28) and rng.random() < 0.8:
            add(day, "expense", rng.choice([6.0, 8.0, 12.0]), "USD", "Shopping & personal care",
                "Card", "toiletries and clothes")
        if weekend and rng.random() < 0.5:
            add(day, "expense", rng.choice([3.0, 4.0, 5.0]), "USD", "Entertainment & social",
                "Cash", "coffee with friends")
        if back in (50, 20):
            add(day, "expense", _riel(rng, 10000, 20000), "KHR", "Health", "Cash", "pharmacy")
        if back == 33:
            add(day, "expense", 10, "USD", "Family, gifts & ceremonies", "Cash", "wedding gift")
    return rows


def presentation_demo_transfers(today=None, days=DEMO_MONTHS_DAYS):
    """SCG-160 demo: ATM withdrawals (bank/QR -> cash) every 2 weeks and one cash deposit."""
    from smartcash.transfers import Transfer
    today = today or date.today()
    rows = [Transfer(today - timedelta(days=back), 20, "USD", "Mobile banking / QR", "Cash",
                     "Demo: ATM withdrawal") for back in range(days - 4, 0, -14)]
    rows.append(Transfer(today - timedelta(days=30), 40000, "KHR", "Cash", "Mobile banking / QR",
                         "Demo: deposit leftover cash"))
    return rows


def reset_demo_data(conn, user_id, today=None):
    """Remove this user's old demo rows, then add ONE fresh 3-month demo set.

    Clicking the button twice never doubles the data. Returns
    {"expenses": n, "income": n} for the rows added.
    """
    clear_demo_data(conn, user_id)
    rows = presentation_demo_rows(today)
    for t in rows:
        add_transaction(conn, user_id, t, is_demo=True, commit=False)
    from smartcash.transfers import add_transfer
    moves = presentation_demo_transfers(today)
    for m in moves:
        add_transfer(conn, user_id, m, is_demo=True, commit=False)
    conn.commit()
    return {"expenses": sum(t.tx_type == "expense" for t in rows),
            "income": sum(t.tx_type == "income" for t in rows),
            "transfers": len(moves)}


def has_demo_data(conn, user_id):
    return conn.execute("SELECT 1 FROM transactions WHERE user_id = ? AND is_demo = 1 LIMIT 1",
                        (user_id,)).fetchone() is not None


def clear_demo_data(conn, user_id):
    conn.execute("DELETE FROM transactions WHERE is_demo = 1 AND user_id = ?", (user_id,))
    conn.execute("DELETE FROM transfers WHERE is_demo = 1 AND user_id = ?", (user_id,))   # SCG-160
    conn.commit()
