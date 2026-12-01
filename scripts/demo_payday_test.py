"""One-command demo for SCG-47 / SC-35 (H1: spending after payday).

Run from the project root:

    .venv/bin/python -m scripts.demo_payday_test

The first two examples use small arrays to show how assumption checks pick the
test and effect size. The third example builds an 8-week (>= 42 days) multi-user
synthetic diary dataset in a temporary SQLite database and runs the full
``payday_spending_test`` pipeline without touching the real database.
"""
from datetime import date, timedelta
import tempfile
from pathlib import Path

from smartcash import auth, db, statistical_tests as st, transactions as tx


def show(title, result):
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)
    print(st.format_payday_result(result))


def main():
    normal = st.compare_payday_windows(
        [4.8, 5.2, 5.0, 5.5, 4.9, 5.1, 5.3, 4.7, 5.0, 5.4],
        [9.8, 10.2, 10.5, 9.9, 10.1, 10.4, 9.7, 10.3, 10.0, 10.6],
    )
    show("DEMO A: normal data, post-payday spending clearly higher", normal)

    skewed = st.compare_payday_windows(
        [0, 0, 1, 1, 2, 2, 2, 3, 4, 15],
        [5, 6, 8, 8, 9, 10, 12, 14, 25, 30],
    )
    show("DEMO B: skewed data, Mann-Whitney U + Rank-biserial r", skewed)

    with tempfile.TemporaryDirectory() as tmp:
        conn = db.connect(Path(tmp) / "payday_demo.db")
        start = date(2026, 9, 1)
        for name, shift in [("study_user_a", 0), ("study_user_b", 3)]:
            uid = auth.create_user(conn, name, "secret123", "secret123")
            for offset in range(56):
                day = start + timedelta(days=offset)
                if offset % 14 == shift:
                    tx.add_transaction(
                        conn, uid,
                        tx.Transaction(day, "income", 80, "USD", "Allowance", "Cash"),
                        is_demo=False,
                    )
                days_since = (offset - shift) % 14
                if offset >= shift and days_since < 3:
                    amount = 10.0 + (offset % 4) * 1.5
                elif offset % 5 == 0:
                    continue                    # 0-spend day still counts in the test
                else:
                    amount = 3.0 + (offset % 3) * 0.75
                tx.add_transaction(
                    conn, uid,
                    tx.Transaction(day, "expense", amount, "USD", "Food & drinks", "Cash"),
                    is_demo=False,
                )
        result = st.payday_spending_test(conn)
        show("DEMO C: 8-week (56-day) two-participant diary database", result)
        conn.close()


if __name__ == "__main__":
    main()
