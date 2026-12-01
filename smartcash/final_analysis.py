"""SCG-49 final analysis: every result the study reports, straight from the database.

notebooks/SCG49_final_analysis.ipynb calls these functions top to bottom. Each
result has an explain_* function that writes its explanation from the numbers,
so the words always match the data the notebook was run on.

Privacy: people are shown as P01, P02 ... (ordered by account id). No usernames,
notes or ids leave this module.
"""
from datetime import date, timedelta

import pandas as pd

from smartcash import descriptive_stats, outliers
from smartcash import study_insights as study
from smartcash.ui import charts

DIGITAL = {"Mobile banking / QR", "Card"}           # the app's payment methods


# ---------------- 1. load ----------------
def load(conn, include_demo=False, as_of=None):
    """(frame, used_demo). One row per transaction with USD = paid - change (SCG-157/42).

    include_demo=False uses real (non-demo) rows; if there are none it falls back
    to demo rows and returns used_demo=True so the notebook can say so loudly."""
    sql = ("SELECT t.user_id, t.tx_date, t.tx_type, t.category, t.payment_method, t.is_demo, "
           "v.usd FROM transactions t JOIN transactions_usd v ON v.id = t.id "
           "WHERE t.user_id IS NOT NULL")
    frame = pd.DataFrame([dict(r) for r in conn.execute(sql)],
                         columns=["user_id", "tx_date", "tx_type", "category", "payment_method",
                                  "is_demo", "usd"])
    if frame.empty:
        return _shape(frame), False
    frame["tx_date"] = [date.fromisoformat(str(d)[:10]) for d in frame.tx_date]
    frame["usd"] = frame.usd.astype(float)
    if as_of is not None:
        frame = frame[frame.tx_date <= as_of]
    used_demo = False
    if not include_demo:
        real = frame[frame.is_demo.fillna(0).astype(int) == 0]
        used_demo = real.empty and not frame.empty
        frame = frame if used_demo else real
    return _shape(frame), used_demo


def _shape(frame):
    ids = sorted(frame.user_id.unique()) if len(frame) else []
    names = {uid: f"P{i + 1:02d}" for i, uid in enumerate(ids)}
    out = frame.assign(participant=frame.user_id.map(names)).drop(columns=["user_id"])
    return out[["participant", "tx_date", "tx_type", "category", "payment_method", "is_demo",
                "usd"]].sort_values(["tx_date", "participant"]).reset_index(drop=True)


def expenses(frame):
    return frame[frame.tx_type == "expense"].reset_index(drop=True)


# ---------------- 2. results ----------------
def overview(frame):
    spend = expenses(frame)
    return {
        "participants": int(frame.participant.nunique()),
        "expenses": int(len(spend)),
        "income_rows": int((frame.tx_type == "income").sum()),
        "first_day": frame.tx_date.min() if len(frame) else None,
        "last_day": frame.tx_date.max() if len(frame) else None,
        "spent_usd": round(float(spend.usd.sum()), 2),
        "income_usd": round(float(frame.loc[frame.tx_type == "income", "usd"].sum()), 2),
    }


def descriptive(spend):
    """(per category, per participant) count, mean, median and IQR in USD."""
    categories, participants, _ = descriptive_stats.descriptive_tables(spend)
    return categories, participants


def payment_split(spend):
    """Cash vs digital: share of spending and of transactions."""
    kind = spend.payment_method.map(lambda m: "Cash" if m == "Cash"
                                    else "Digital" if m in DIGITAL else "Other")
    out = spend.assign(kind=kind).groupby("kind").agg(usd=("usd", "sum"),
                                                      transactions=("usd", "size")).reset_index()
    out["share_percent"] = (out.usd / out.usd.sum() * 100).round(1)
    out["usd"] = out.usd.round(2)
    return out.sort_values("usd", ascending=False).reset_index(drop=True)


def monthly_totals(frame):
    """Group income and spending per month ('YYYY-MM')."""
    if frame.empty:
        return pd.DataFrame(columns=["month", "income", "spending"])
    out = (frame.assign(month=[f"{d:%Y-%m}" for d in frame.tx_date])
           .pivot_table(index="month", columns="tx_type", values="usd", aggfunc="sum",
                        fill_value=0.0)
           .reindex(columns=["income", "expense"], fill_value=0.0).round(2).reset_index())
    out.columns.name = None
    return out.rename(columns={"expense": "spending"})


def weekly_forecast_check(spend):
    """Baseline forecast (average of the 4 weeks before) vs the real group spending per person."""
    if spend.empty:
        return None
    people = spend.participant.nunique()
    rows = [{"tx_date": d.isoformat(), "tx_type": "expense", "usd": u / people}
            for d, u in zip(spend.tx_date, spend.usd)]
    first, last = spend.tx_date.min(), spend.tx_date.max()
    weekly = charts.spending_trend(rows, first, last)
    # Only full Monday-Sunday weeks inside the data, so a half week never looks like a drop.
    start_days = [d.date() for d in weekly.week_start]
    full = [first <= d and d + timedelta(days=6) <= last for d in start_days]
    weekly = weekly[full].reset_index(drop=True)
    weekly["week_label"] = [f"{d:%d %b %Y}" for d in weekly.week_start]
    return charts.forecast_accuracy(weekly)


# ---------------- 3. explanations (written from the numbers) ----------------
def money(value):
    return f"${value:,.2f}"


def explain_overview(info, used_demo):
    if not info["expenses"]:
        return "The database has no expenses yet, so there is nothing to analyse."
    source = ("DEMO data (no real diary data yet): the results below only show the method "
              "works and must NOT be reported as findings." if used_demo
              else "real data only (demo rows left out).")
    return (f"The analysis uses {info['expenses']} expenses and {info['income_rows']} income "
            f"records from {info['participants']} participant(s), "
            f"{info['first_day']:%d %b %Y} to {info['last_day']:%d %b %Y}, {source} "
            f"Total spending is {money(info['spent_usd'])} and total income "
            f"{money(info['income_usd'])}. All amounts are USD at the NBC rate of each "
            "transaction's day, with change received taken off.")


def explain_outliers(flagged, before, after):
    if flagged.empty:
        return ("No expense is outside the IQR fences of its category, so nothing was removed "
                f"and all {before} expenses are used.")
    removed = int((flagged.decision == outliers.REMOVE).sum())
    kept = len(flagged) - removed
    return (f"{len(flagged)} expense(s) are unusual for their category. {removed} were removed "
            f"as likely typing mistakes and {kept} kept as real but unusual (reasons in the "
            f"table). Every result below uses the {after} remaining expenses.")


def explain_categories(categories):
    if categories.empty:
        return "No categories to describe."
    top = categories.sort_values("mean", ascending=False).iloc[0]
    skewed = categories[categories["mean"] > categories["median"] * 1.5]
    text = (f"{top.category} has the highest average expense ({money(top['mean'])}, median "
            f"{money(top['median'])}). The median is the typical amount; the IQR is the spread "
            "of the middle half. ")
    if len(skewed):
        text += (f"In {', '.join(skewed.category)} the mean is well above the median, so a few "
                 "large payments pull the average up; use the median for a typical amount there.")
    else:
        text += "Means and medians are close in every category, so a few big payments do not distort the averages."
    return text


def explain_participants(participants):
    if len(participants) < 2:
        return ("Only one participant, so differences between people can't be compared yet.")
    high = participants.sort_values("median", ascending=False).iloc[0]
    low = participants.sort_values("median").iloc[0]
    return (f"Typical (median) expense ranges from {money(low['median'])} ({low.participant}) "
            f"to {money(high['median'])} ({high.participant}) across {len(participants)} "
            "participants. Participants are coded P01, P02 ... so nobody can be identified.")


def explain_share(shares):
    if shares.empty:
        return "No spending to split by category."
    top3 = shares.head(3)
    listed = ", ".join(f"{r.category} {r.share_percent:.1f}%" for r in top3.itertuples())
    return (f"The three biggest categories take {top3.share_percent.sum():.1f}% of all spending "
            f"({listed}). Shares add up to 100% of the group's spending.")


def explain_payday(curve):
    if curve.empty:
        return "Not enough days to draw the day-of-month curve."
    early = curve[curve.day_of_month <= 10].usd.mean()
    late = curve[curve.day_of_month > 20].usd.mean()
    if pd.isna(early) or pd.isna(late):
        return ("The data does not yet cover both the start and the end of a month, "
                "so early and late month can't be compared.")
    word = "more" if early > late else "less"
    return (f"On days 1-10 a participant spends {money(early)} a day on average, against "
            f"{money(late)} on days 21-31: {word} at the start of the month. This is a "
            "description only; whether the gap is real is tested in SCG-47 (H1).")


def explain_weekday(split):
    values = split.set_index("day_type").usd
    weekday, weekend = float(values.get("Weekday", 0)), float(values.get("Weekend", 0))
    if not weekday and not weekend:
        return "No spending to compare weekdays and weekends."
    word = "more" if weekend > weekday else "less"
    return (f"An average weekend day costs {money(weekend)} per person, a weekday "
            f"{money(weekday)}: weekends cost {word}. Days with no spending count as $0, so "
            "the two are fair to compare. The statistical test is SCG-45.")


def explain_payment(split):
    if split.empty:
        return "No spending to split by payment method."
    parts = ", ".join(f"{r.kind} {r.share_percent:.1f}% of the money in {r.transactions} "
                      "payments" for r in split.itertuples())
    return (f"{parts}. Comparing the share of money with the number of payments shows whether "
            "one method is used for bigger amounts. The statistical test is SCG-48 (H4).")


def explain_monthly(monthly):
    if monthly.empty:
        return "No months to show."
    full = monthly.copy()
    full["net"] = full.income - full.spending
    worst = full.sort_values("net").iloc[0]
    return (f"{len(full)} month(s) are covered. The tightest month is {worst.month} "
            f"(income {money(worst.income)}, spending {money(worst.spending)}). The first and "
            "last month may be partial, so compare full months only.")


def explain_forecast(check):
    if check is None:
        return ("Fewer than 5 weeks of data, so the 4-week-average forecast can't be "
                "checked against real weeks yet.")
    share = f" (about {check['percent']}% of a typical week)" if check["percent"] is not None else ""
    return (f"Predicting each week as the average of the 4 weeks before it is off by "
            f"{money(check['mae'])} per person on average{share}, over {len(check['checks'])} "
            "weeks. This is the baseline any better model (SCG-59 to SCG-61) has to beat.")
