"""SCG-44 outlier analysis: flag unusual expenses, then keep or remove each one with a reason.

Rule (applied per category, on the USD value):
1. Flag   - Tukey IQR fences: below Q1 - 1.5 x IQR or above Q3 + 1.5 x IQR.
            Only categories with at least MIN_ROWS expenses are checked; with fewer
            the quartiles mean little. The z-score (distance from the category mean
            in standard deviations) is shown as a second check; |z| > 3 is "extreme".
2. Decide - Remove only when the amount is very likely a typing mistake:
            more than ERROR_RATIO x the category median in an everyday category
            (an extra zero, or riel typed into the dollar box).
            Keep everything else, with the reason it is believable:
            - large one-off payments are normal in "lumpy" categories (rent, fees ...)
            - otherwise it is unusual but possible, so the median is used for typical values.
Removed rows are left out of group results; the data in the database is never changed.
"""
import pandas as pd

MIN_ROWS = 8
IQR_FACTOR = 1.5
Z_EXTREME = 3.0
ERROR_RATIO = 10

# Categories where a single big payment is normal (monthly rent, term fees, a wedding gift ...).
LUMPY = {"Rent & utilities", "Education", "Family, gifts & ceremonies", "Health",
         "Shopping & personal care", "Other"}

KEEP, REMOVE = "Keep", "Remove"
COLUMNS = ["category", "usd", "direction", "low_fence", "high_fence", "median", "z_score",
           "decision", "reason"]


def flag(frame, value="usd", group="category"):
    """Every flagged row of `frame` with its fences, z-score, decision and reason.

    `frame` needs a category column and a USD column; other columns are kept as they are."""
    found = []
    for category, rows in frame.groupby(group):
        if len(rows) < MIN_ROWS:
            continue
        values = rows[value].astype(float)
        q1, q3 = values.quantile(.25), values.quantile(.75)
        spread = q3 - q1
        low, high = q1 - IQR_FACTOR * spread, q3 + IQR_FACTOR * spread
        median, mean, std = values.median(), values.mean(), values.std(ddof=0)
        for index, amount in values.items():
            if low <= amount <= high:
                continue
            z = (amount - mean) / std if std else 0.0
            direction = "high" if amount > high else "low"
            decision, reason = decide(category, amount, median, direction)
            found.append({**rows.loc[index].to_dict(), "direction": direction,
                          "low_fence": round(low, 2), "high_fence": round(high, 2),
                          "median": round(median, 2), "z_score": round(z, 2),
                          "decision": decision, "reason": reason, "_index": index})
    if not found:
        return pd.DataFrame(columns=COLUMNS + ["_index"])
    return pd.DataFrame(found).sort_values(["category", "usd"], ascending=[True, False])


def decide(category, amount, median, direction):
    """(Keep or Remove, reason) for one flagged expense."""
    times = amount / median if median > 0 else float("inf")
    if direction == "low":
        return KEEP, (f"Small for {category} (median ${median:,.2f}) but possible, "
                      "e.g. a snack or a shared cost. Kept.")
    if category not in LUMPY and times > ERROR_RATIO:
        return REMOVE, (f"{times:,.0f}x the usual {category} expense (median ${median:,.2f}). "
                        "Most likely a typing mistake (an extra zero, or riel typed as dollars). "
                        "Removed from group results.")
    if category in LUMPY:
        return KEEP, (f"Large one-off payments are normal in {category} "
                      f"(median ${median:,.2f}). Kept.")
    return KEEP, (f"{times:,.1f}x the usual {category} expense (median ${median:,.2f}), "
                  "unusual but possible. Kept; typical values use the median.")


def clean(frame, flagged=None):
    """`frame` without the rows decided Remove."""
    flagged = flag(frame) if flagged is None else flagged
    drop = flagged.loc[flagged.decision == REMOVE, "_index"] if len(flagged) else []
    return frame.drop(index=list(drop))


def summary(flagged):
    """Counts only (no single records): category, direction, decision, reason type, number."""
    if flagged.empty:
        return pd.DataFrame(columns=["category", "direction", "decision", "expenses"])
    out = (flagged.groupby(["category", "direction", "decision"]).size()
           .reset_index(name="expenses"))
    return out.sort_values(["decision", "expenses"], ascending=[False, False]).reset_index(drop=True)
