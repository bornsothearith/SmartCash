"""Descriptive statistics for the explicitly synthetic Sprint 4 exploration."""

import pandas as pd


def prepare_synthetic(rows, participants=5, khr_per_usd=4100.0):
    """Create an analysis frame; refuses unlabeled or non-synthetic records."""
    if not rows or any(row.get("source") != "synthetic" for row in rows):
        raise ValueError("SCG-43 accepts only rows labelled source=synthetic.")
    frame = pd.DataFrame(rows).copy()
    frame = frame[(frame.problem == "") & (frame.tx_type == "expense")].reset_index(drop=True)
    frame["participant"] = [f"SYN-{i % participants + 1:02d}" for i in range(len(frame))]
    frame["usd"] = frame.apply(
        lambda row: float(row.amount) if row.currency == "USD" else float(row.amount) / khr_per_usd,
        axis=1,
    )
    return frame


def _summary(frame, group):
    grouped = frame.groupby(group).usd
    result = grouped.agg(count="count", mean="mean", median="median").reset_index()
    q1, q3 = grouped.quantile(.25), grouped.quantile(.75)
    result["iqr"] = result[group].map((q3 - q1).to_dict())
    for column in ["mean", "median", "iqr"]:
        result[column] = result[column].round(2)
    return result


def descriptive_tables(frame):
    """Category/user distributions and category shares in USD."""
    category = _summary(frame, "category").sort_values("mean", ascending=False)
    participant = _summary(frame, "participant").sort_values("participant")
    shares = frame.groupby("category", as_index=False).usd.sum().sort_values("usd", ascending=False)
    shares["share_percent"] = (shares.usd / shares.usd.sum() * 100).round(2)
    shares["usd"] = shares.usd.round(2)
    return category.reset_index(drop=True), participant.reset_index(drop=True), shares.reset_index(drop=True)
