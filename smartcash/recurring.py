"""SCG-79 Recurring transactions: weekly or monthly rules that add entries automatically.

- A rule is a normal transaction "template" plus a frequency and a start date.
- run_due() adds every occurrence that is due up to today (it catches up after days away).
- No duplicates: each (rule, date) is claimed once in recurring_runs (primary key), so
  running twice, two open tabs, or deleting a generated entry never re-creates it.
- Monthly rules on the 29th-31st fall on the last day of shorter months.
"""
import calendar
from dataclasses import dataclass
from datetime import date, timedelta

from smartcash import transactions as tx

FREQUENCIES = ["weekly", "monthly"]
MAX_CATCH_UP = 400          # safety: never create more than this in one run


@dataclass
class Rule:
    template: tx.Transaction          # tx_date = first date
    frequency: str


def _add_months(day, months, anchor_day):
    month0 = day.month - 1 + months
    year, month = day.year + month0 // 12, month0 % 12 + 1
    return date(year, month, min(anchor_day, calendar.monthrange(year, month)[1]))


def due_dates(start, frequency, until):
    """All occurrence dates from start up to and including `until`."""
    out, n = [], 0
    while len(out) < MAX_CATCH_UP:
        day = (start + timedelta(weeks=n) if frequency == "weekly"
               else _add_months(start, n, start.day))
        if day > until:
            break
        out.append(day)
        n += 1
    return out


def validate_rule(rule: Rule):
    problems = list(tx.validate_transaction(rule.template))
    if rule.frequency not in FREQUENCIES:
        problems.append("Repeat must be weekly or monthly.")
    return problems


def add_rule(conn, user_id, rule: Rule):
    if not user_id:
        raise ValueError("You must be logged in.")
    problems = validate_rule(rule)
    if problems:
        raise ValueError(" ".join(problems))
    t = rule.template
    change_amount, change_currency = tx._change(t)
    row = conn.execute(
        "INSERT INTO recurring_rules (user_id, tx_type, amount, currency, category,"
        " payment_method, note, change_amount, change_currency, frequency, start_date, active)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1) RETURNING id",
        (user_id, t.tx_type, float(t.amount), t.currency, t.category, t.payment_method,
         (t.note or "").strip(), change_amount, change_currency, rule.frequency,
         t.tx_date.isoformat())).fetchone()
    conn.commit()
    return row["id"] if hasattr(row, "keys") else row[0]


def list_rules(conn, user_id, active_only=True):
    sql = "SELECT * FROM recurring_rules WHERE user_id = ?"
    if active_only:
        sql += " AND active = 1"
    return [dict(r) for r in conn.execute(sql + " ORDER BY id", (user_id,))]


def stop_rule(conn, user_id, rule_id):
    cur = conn.execute("UPDATE recurring_rules SET active = 0 WHERE id = ? AND user_id = ?",
                       (rule_id, user_id))
    conn.commit()
    if cur.rowcount != 1:
        raise ValueError("Recurring rule was not found.")


def run_due(conn, user_id, today=None):
    """Add every due, not-yet-created occurrence of this user's active rules. Returns how many."""
    today = today or date.today()
    created = 0
    for r in list_rules(conn, user_id):
        start = date.fromisoformat(str(r["start_date"])[:10])
        for day in due_dates(start, r["frequency"], today):
            claimed = conn.execute(
                "INSERT INTO recurring_runs (rule_id, user_id, due_date) VALUES (?, ?, ?)"
                " ON CONFLICT (rule_id, due_date) DO NOTHING RETURNING rule_id",
                (r["id"], user_id, day.isoformat())).fetchone()
            if claimed is None:
                continue                                   # already created once: never again
            tx.add_transaction(conn, user_id, tx.Transaction(
                day, r["tx_type"], float(r["amount"]), r["currency"], r["category"],
                r["payment_method"], f"Recurring: {r['note']}".strip().rstrip(":"),
                float(r["change_amount"] or 0), r["change_currency"] or ""), commit=False)
            created += 1
    conn.commit()
    return created


def describe(r):
    every = "every week" if r["frequency"] == "weekly" else f"every month on day {str(r['start_date'])[8:10].lstrip('0')}"
    money = f"{float(r['amount']):,.2f} USD" if r["currency"] == "USD" else f"{float(r['amount']):,.0f} KHR"
    return f"{r['tx_type'].capitalize()} · {r['category']} · {money} · {every}"
