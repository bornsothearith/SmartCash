"""SCG-71 / SCG-67: score the usability test sheet (tasks, SUS, willingness to pay).

Run:  python scripts/score_usability.py docs/usability-results.csv
The sheet layout is described in docs/usability-test.md. This script only counts what is
in the sheet; it never adds or guesses answers.
"""
import sys
from statistics import mean, median

import pandas as pd

TASKS = [f"t{i}" for i in range(1, 8)]
SUS = [f"sus{i}" for i in range(1, 11)]
WTP = ["yes", "maybe", "no"]


def sus_score(answers):
    """10 answers (1-5) -> 0-100. Odd items: answer - 1; even items: 5 - answer; sum x 2.5."""
    total = sum((a - 1) if i % 2 == 0 else (5 - a) for i, a in enumerate(answers))
    return total * 2.5


def check(sheet):
    """Raise ValueError with every problem found; return the sheet ready to score."""
    missing = [c for c in ["participant"] + TASKS + SUS + ["wtp", "wtp_max_usd"]
               if c not in sheet.columns]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")
    if sheet.empty:
        raise ValueError("no rows: run the sessions and add one row per person first")
    problems = []
    for n, row in sheet.iterrows():
        who = row["participant"] if pd.notna(row["participant"]) else f"row {n + 2}"
        if any(row[t] not in (0, 1) for t in TASKS):
            problems.append(f"{who}: tasks must be 0 or 1")
        if any(pd.isna(row[s]) or row[s] not in (1, 2, 3, 4, 5) for s in SUS):
            problems.append(f"{who}: SUS answers must be 1 to 5")
        if str(row["wtp"]).strip().lower() not in WTP:
            problems.append(f"{who}: wtp must be yes, maybe or no")
        if pd.isna(row["wtp_max_usd"]) or float(row["wtp_max_usd"]) < 0:
            problems.append(f"{who}: wtp_max_usd must be 0 or more")
    if sheet["participant"].duplicated().any():
        problems.append("the same participant code is used twice")
    if problems:
        raise ValueError("; ".join(problems))
    return sheet.assign(wtp=sheet["wtp"].str.strip().str.lower())


def score(sheet):
    sheet = check(sheet)
    people = len(sheet)
    sus = [sus_score([int(row[s]) for s in SUS]) for _, row in sheet.iterrows()]
    return {
        "people": people,
        "task_done_pct": {t: round(sheet[t].mean() * 100) for t in TASKS},
        "overall_done_pct": round(sheet[TASKS].to_numpy().mean() * 100),
        "sus_each": dict(zip(sheet["participant"], sus)),
        "sus_average": round(mean(sus), 1),
        "wtp_pct": {w: round((sheet["wtp"] == w).sum() / people * 100) for w in WTP},
        "wtp_max_median": float(median(sheet["wtp_max_usd"].astype(float))),
    }


def main(path):
    try:
        result = score(pd.read_csv(path))
    except ValueError as error:
        print(f"Cannot score {path}: {error}")
        return 1
    print(f"People tested: {result['people']}" +
          ("  (target is 8+)" if result["people"] < 8 else ""))
    print("Tasks done without help:")
    for task, pct in result["task_done_pct"].items():
        print(f"  {task.upper()}: {pct}%")
    print(f"  Overall: {result['overall_done_pct']}%")
    print("SUS per person: " + ", ".join(f"{p} {s:g}" for p, s in result["sus_each"].items()))
    print(f"SUS average: {result['sus_average']} (68 = average)")
    w = result["wtp_pct"]
    print(f"Would pay the tested price: yes {w['yes']}%, maybe {w['maybe']}%, no {w['no']}%")
    print(f"Most they would pay (median): ${result['wtp_max_median']:g} a month")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
