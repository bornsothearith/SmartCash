"""SCG-76 (Premium) savings goals: a goal, a target date, progress and a feasibility estimate.

Feasibility compares what the goal needs per month with what the user really
saved (income - spending) on average in their last full months, read from the
monthly_totals view (SCG-42). It is an estimate, not a promise.
"""
from datetime import date

from smartcash import summaries

HISTORY_MONTHS = 3          # full months used for the average monthly saving
DAYS_PER_MONTH = 30.44
MAX_NAME = 60

REACHED, ON_TRACK, TIGHT, UNLIKELY, PASSED, NO_HISTORY = (
    "Reached", "On track", "Tight", "Not likely", "Date passed", "Not enough history")


# ---------------- saving goals ----------------
def create_goal(conn, user_id, name, target_usd, target_date, saved_usd=0.0, today=None):
    """Save a new goal. Raises ValueError with a plain message for bad input."""
    today = today or date.today()
    name = (name or "").strip()
    if not name:
        raise ValueError("Give the goal a name, e.g. \"New laptop\".")
    if len(name) > MAX_NAME:
        raise ValueError(f"Keep the name to {MAX_NAME} characters or fewer.")
    target_usd, saved_usd = round(float(target_usd), 2), round(float(saved_usd), 2)
    if target_usd <= 0:
        raise ValueError("The target amount must be more than $0.")
    if saved_usd < 0:
        raise ValueError("The amount already saved can't be negative.")
    if target_date <= today:
        raise ValueError("Pick a target date in the future.")
    cur = conn.execute(
        "INSERT INTO savings_goals (user_id, name, target_usd, saved_usd, target_date) "
        "VALUES (?, ?, ?, ?, ?) RETURNING id",
        (user_id, name, target_usd, saved_usd, target_date.isoformat()))
    goal_id = cur.fetchone()["id"]
    conn.commit()
    return goal_id


def list_goals(conn, user_id):
    rows = conn.execute(
        "SELECT id, name, target_usd, saved_usd, target_date FROM savings_goals "
        "WHERE user_id = ? ORDER BY target_date, id", (user_id,)).fetchall()
    return [{"id": r["id"], "name": r["name"], "target_usd": float(r["target_usd"]),
             "saved_usd": float(r["saved_usd"]),
             "target_date": date.fromisoformat(str(r["target_date"])[:10])} for r in rows]


def add_saving(conn, user_id, goal_id, amount_usd):
    """Put money aside for a goal (a negative amount takes some back out)."""
    amount_usd = round(float(amount_usd), 2)
    goal = next((g for g in list_goals(conn, user_id) if g["id"] == goal_id), None)
    if goal is None:
        raise ValueError("That goal doesn't exist.")
    if amount_usd == 0:
        raise ValueError("Enter an amount other than $0.")
    if goal["saved_usd"] + amount_usd < 0:
        raise ValueError(f"You can take out at most ${goal['saved_usd']:,.2f}.")
    conn.execute("UPDATE savings_goals SET saved_usd = ? WHERE id = ? AND user_id = ?",
                 (round(goal["saved_usd"] + amount_usd, 2), goal_id, user_id))
    conn.commit()


def delete_goal(conn, user_id, goal_id):
    conn.execute("DELETE FROM savings_goals WHERE id = ? AND user_id = ?", (goal_id, user_id))
    conn.commit()


# ---------------- feasibility ----------------
def _month_key(day):
    return f"{day.year:04d}-{day.month:02d}"


def _months_before(today, n):
    """Keys of the n full months before today's month, oldest first."""
    keys, year, month = [], today.year, today.month
    for _ in range(n):
        month -= 1
        if month == 0:
            year, month = year - 1, 12
        keys.append(f"{year:04d}-{month:02d}")
    return keys[::-1]


def average_monthly_saving(conn, user_id, today=None, months=HISTORY_MONTHS):
    """Average (income - spending) per month over the last full months that have data.

    Returns (average USD or None if there is no history, months used)."""
    today = today or date.today()
    keys = _months_before(today, months)
    rows = summaries.monthly(conn, user_id, keys[0], keys[-1])
    if not rows:
        return None, 0
    net = {}
    for r in rows:
        sign = 1 if r["tx_type"] == "income" else -1
        net[r["month"]] = net.get(r["month"], 0.0) + sign * r["total_usd"]
    first = min(net)                       # count months from the first one with data
    used = [k for k in keys if k >= first]
    return round(sum(net.get(k, 0.0) for k in used) / len(used), 2), len(used)


def feasibility(goal, avg_saving, today=None):
    """{'status', 'percent', 'left', 'months_left', 'needed_per_month', 'message'} for one goal."""
    today = today or date.today()
    left = round(max(goal["target_usd"] - goal["saved_usd"], 0.0), 2)
    percent = min(goal["saved_usd"] / goal["target_usd"] * 100, 100.0)
    days = (goal["target_date"] - today).days
    months_left = max(days / DAYS_PER_MONTH, 0.0)
    needed = round(left / max(months_left, 1.0), 2)       # less than a month: all of it now
    out = {"percent": percent, "left": left, "months_left": months_left,
           "needed_per_month": needed}
    if left == 0:
        return {**out, "status": REACHED, "needed_per_month": 0.0,
                "message": f"Goal reached: ${goal['saved_usd']:,.2f} saved of "
                           f"${goal['target_usd']:,.2f}."}
    if days < 0:
        return {**out, "status": PASSED,
                "message": f"The target date has passed with ${left:,.2f} still to save. "
                           "Pick a later date or a smaller target."}
    when = f"by {goal['target_date']:%d %b %Y}"
    need_text = f"You need ${needed:,.2f} a month {when}"
    if avg_saving is None:
        return {**out, "status": NO_HISTORY,
                "message": f"{need_text}. Record a full month of income and spending to see "
                           "whether that is realistic."}
    pace = f"you saved about ${avg_saving:,.2f} a month recently" if avg_saving > 0 else \
        "you spent more than you earned in recent months"
    if avg_saving >= needed:
        status, advice = ON_TRACK, "Keep it up."
    elif avg_saving >= needed * 0.5:
        status = TIGHT
        advice = (f"Save ${needed - avg_saving:,.2f} more a month, or move the date later.")
    else:
        status = UNLIKELY
        later = (f" At your current pace it would take about {left / avg_saving:,.0f} months."
                 if avg_saving > 0 else "")
        advice = f"Spend less, earn more, or choose a later date or a smaller target.{later}"
    return {**out, "status": status, "message": f"{need_text}; {pace}. {advice}"}
