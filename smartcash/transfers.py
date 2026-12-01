"""SCG-160 Transfers: moving money between your own accounts (e.g. ATM: bank -> cash).

A transfer is NOT income and NOT spending. Transfers live in their own table,
so every total, chart and KPI (which read the transactions table) never counts them.
"""
from dataclasses import dataclass
from datetime import date

from smartcash.validation import CURRENCIES, PAYMENT_METHODS

ACCOUNTS = PAYMENT_METHODS          # Cash, Mobile banking / QR, Card, Other


@dataclass
class Transfer:
    tx_date: date
    amount: float
    currency: str
    from_account: str
    to_account: str
    note: str = ""


def validate_transfer(t: Transfer, today=None):
    """Return a list of plain problems. Empty list = valid."""
    today = today or date.today()
    errors = []
    if t.amount is None or t.amount <= 0:
        errors.append("Amount must be more than 0.")
    if t.currency not in CURRENCIES:
        errors.append("Currency must be USD or KHR.")
    elif t.currency == "KHR" and t.amount and t.amount != int(t.amount):
        errors.append("Riel amounts must be whole numbers.")
    if t.from_account not in ACCOUNTS or t.to_account not in ACCOUNTS:
        errors.append("Pick both accounts from the list.")
    elif t.from_account == t.to_account:
        errors.append("From and To must be different accounts.")
    if not isinstance(t.tx_date, date) or t.tx_date > today:
        errors.append("Date can't be in the future.")
    if len(t.note or "") > 200:
        errors.append("Note must be 200 characters or fewer.")
    return errors


def add_transfer(conn, user_id, t: Transfer, is_demo=False, commit=True):
    if not user_id:
        raise ValueError("You must be logged in.")
    errors = validate_transfer(t)
    if errors:
        raise ValueError(" ".join(errors))
    row = conn.execute(
        "INSERT INTO transfers (user_id, tx_date, amount, currency, from_account, to_account,"
        " note, is_demo) VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
        (user_id, t.tx_date.isoformat(), float(t.amount), t.currency, t.from_account,
         t.to_account, (t.note or "").strip(), int(is_demo))).fetchone()
    if commit:
        conn.commit()
    return row["id"] if hasattr(row, "keys") else row[0]


def list_transfers(conn, user_id, start=None, end=None):
    """This user's transfers, newest first."""
    sql, params = "SELECT * FROM transfers WHERE user_id = ?", [user_id]
    if start:
        sql += " AND tx_date >= ?"
        params.append(start.isoformat())
    if end:
        sql += " AND tx_date <= ?"
        params.append(end.isoformat())
    return [dict(r) for r in conn.execute(sql + " ORDER BY tx_date DESC, id DESC", params)]


def delete_transfer(conn, user_id, transfer_id):
    cur = conn.execute("DELETE FROM transfers WHERE id = ? AND user_id = ?", (transfer_id, user_id))
    conn.commit()
    if cur.rowcount != 1:
        raise ValueError("Transfer was not found.")


def label(row):
    """'Mobile banking / QR → Cash' for the list."""
    return f"{row['from_account']} → {row['to_account']}"
