"""One-command demo for SCG-45 / SC-33 (H2: weekday vs weekend spending).

Run from the project root:

    .venv/bin/python -m scripts.demo_weekend_test

The first two examples use made-up numbers to show how the assumption checks
choose a different test. The last example uses the app's normal demo data in a
temporary database, so it never touches the real database.
"""
import tempfile
from pathlib import Path

from smartcash import auth, db, statistical_tests as st, transactions as tx
from smartcash import study_insights as study


def show(title, result):
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)
    print(st.format_result(result))


def main():
    normal = st.compare_day_types(
        [8, 9.5, 10, 11, 10.5, 9, 10.2, 9.8, 10.4, 9.6],
        [13, 14.5, 15, 16, 15.5, 14, 15.2, 14.8, 15.4, 14.6],
    )
    show("DEMO A: normal data, weekend clearly higher", normal)

    skewed = st.compare_day_types(
        [1, 1, 1, 1, 1, 1, 1, 1, 2, 3],
        [5, 5, 5, 5, 5, 5, 5, 5, 20, 25],
    )
    show("DEMO B: skewed data, so the non-parametric test is used", skewed)

    with tempfile.TemporaryDirectory() as tmp:
        conn = db.connect(Path(tmp) / "demo.db")
        uid = auth.create_user(conn, "demo_student", "secret123", "secret123")
        tx.reset_demo_data(conn, uid)
        frame, people = study.group_expenses(conn)
        split = study.weekday_vs_weekend(frame, people)
        print("\n" + "=" * 72)
        print("DEMO C: the app's 8-week demo data (one fake user)")
        print("=" * 72)
        print(split.to_string(index=False))
        show("Statistical test on the demo data",
             st.weekend_spending_test(frame, people))
        conn.close()


if __name__ == "__main__":
    main()
