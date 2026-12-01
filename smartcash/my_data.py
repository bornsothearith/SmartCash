"""SCG-159 Leave the study and delete my data.

- export_csv(): everything the user recorded, as one CSV, to keep BEFORE deleting.
- delete_everything(): removes the user's rows from every table (raw, clean, settings,
  goals, ...) and the account itself, checks with SQL that 0 rows are left, and writes
  a log entry with a random reference code only (no name, no user id).
- The summary views (SCG-42, "analytics tables") are computed from `transactions`,
  so they are empty for the user as soon as the rows are gone.
"""
import csv
import io
import json
import secrets
from datetime import datetime, timezone

# Every table that holds a user's data (all have a user_id column).
DATA_TABLES = ["transactions", "transfers", "diary_raw", "diary_import_keys",
               "diary_consents", "budgets", "savings_goals", "user_settings",
               "recurring_runs", "recurring_rules"]


def _table_exists(conn, table):
    try:
        conn.execute(f"SELECT 1 FROM {table} WHERE 1 = 0")
        return True
    except Exception:
        return False


def existing_tables(conn):
    """Which DATA_TABLES exist here. Checked BEFORE any delete: on PostgreSQL a failed
    check inside the delete would cancel the whole transaction."""
    return [t for t in DATA_TABLES if _table_exists(conn, t)]


def remaining_rows(conn, user_id, tables=None):
    """The SQL check: {table: rows still stored for this user} (+ the account itself)."""
    tables = existing_tables(conn) if tables is None else tables
    counts = {t: conn.execute(f"SELECT COUNT(*) AS n FROM {t} WHERE user_id = ?",
                              (user_id,)).fetchone()["n"] for t in tables}
    counts["users"] = conn.execute("SELECT COUNT(*) AS n FROM users WHERE id = ?",
                                   (user_id,)).fetchone()["n"]
    return counts


def export_csv(conn, user_id):
    """One CSV with every transaction and transfer of this user (UTF-8, opens in Excel)."""
    out = io.StringIO()
    fields = ["record", "tx_date", "tx_type", "amount", "currency", "change_amount",
              "change_currency", "category", "payment_method", "from_account", "to_account",
              "note", "is_demo"]
    w = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    for r in conn.execute("SELECT * FROM transactions WHERE user_id = ? ORDER BY tx_date, id",
                          (user_id,)):
        w.writerow({**dict(r), "record": "transaction"})
    if _table_exists(conn, "transfers"):
        for r in conn.execute("SELECT * FROM transfers WHERE user_id = ? ORDER BY tx_date, id",
                              (user_id,)):
            w.writerow({**dict(r), "record": "transfer", "tx_type": "transfer"})
    return out.getvalue().encode("utf-8-sig")


def delete_everything(conn, user_id):
    """Delete all of the user's data and account. Returns the anonymous reference code.

    Everything happens in one database transaction: either all rows go, or none.
    """
    if not user_id:
        raise ValueError("You must be logged in.")
    tables = existing_tables(conn)
    before = remaining_rows(conn, user_id, tables)
    reference = "DEL-" + secrets.token_hex(4).upper()          # random, not linked to the user
    try:
        for table in tables:
            conn.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        left = remaining_rows(conn, user_id, tables)           # the SQL check
        if any(left.values()):
            raise RuntimeError(f"Rows left after delete: {left}")
        conn.execute(
            "INSERT INTO deletion_log (reference, deleted_at, rows_deleted, verified_zero)"
            " VALUES (?, ?, ?, 1)",
            (reference, datetime.now(timezone.utc).isoformat(timespec="seconds"),
             json.dumps({t: n for t, n in before.items() if n})))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return reference


def log_entry(conn, reference):
    row = conn.execute("SELECT * FROM deletion_log WHERE reference = ?", (reference,)).fetchone()
    return dict(row) if row else None
