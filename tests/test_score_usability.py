"""SCG-71 / SCG-67 scoring script. The rows here are SYNTHETIC test rows, not real results."""
from pathlib import Path

import pandas as pd
import pytest

from scripts import score_usability as su

TEMPLATE = Path(__file__).resolve().parents[1] / "docs" / "usability-results-template.csv"


def row(code, tasks, sus, wtp, most):
    data = {"participant": code, "date": "2026-12-01", "wtp": wtp, "wtp_max_usd": most,
            "comments": "synthetic"}
    data.update(dict(zip(su.TASKS, tasks)))
    data.update(dict(zip(su.SUS, sus)))
    return data


def test_sus_formula_matches_the_standard():
    assert su.sus_score([5, 1] * 5) == 100
    assert su.sus_score([1, 5] * 5) == 0
    assert su.sus_score([3] * 10) == 50
    assert su.sus_score([4, 2, 4, 2, 4, 2, 4, 2, 4, 2]) == 75


def test_scores_tasks_sus_and_wtp():
    sheet = pd.DataFrame([
        row("S01", [1, 1, 1, 1, 1, 1, 1], [5, 1] * 5, "yes", 1),
        row("S02", [1, 0, 1, 1, 0, 1, 1], [3] * 10, "Maybe ", 0.5),
        row("S03", [1, 1, 0, 1, 1, 1, 0], [4, 2] * 5, "no", 0),
        row("S04", [1, 1, 1, 0, 1, 1, 1], [1, 5] * 5, "yes", 2),
    ])
    r = su.score(sheet)
    assert r["people"] == 4
    assert r["task_done_pct"]["t1"] == 100 and r["task_done_pct"]["t2"] == 75
    assert r["overall_done_pct"] == round(23 / 28 * 100)
    assert r["sus_each"] == {"S01": 100, "S02": 50, "S03": 75, "S04": 0}
    assert r["sus_average"] == 56.2                                   # 56.25, rounded
    assert r["wtp_pct"] == {"yes": 50, "maybe": 25, "no": 25}
    assert r["wtp_max_median"] == 0.75


def test_empty_template_is_refused():
    with pytest.raises(ValueError, match="no rows"):
        su.score(pd.read_csv(TEMPLATE))


@pytest.mark.parametrize("bad, message", [
    (row("S01", [1, 1, 1, 1, 1, 1, 2], [3] * 10, "yes", 1), "tasks must be 0 or 1"),
    (row("S01", [1] * 7, [3] * 9 + [6], "yes", 1), "SUS answers must be 1 to 5"),
    (row("S01", [1] * 7, [3] * 10, "sure", 1), "wtp must be"),
    (row("S01", [1] * 7, [3] * 10, "yes", -1), "wtp_max_usd"),
])
def test_bad_rows_are_refused(bad, message):
    with pytest.raises(ValueError, match=message):
        su.score(pd.DataFrame([bad]))


def test_main_prints_a_summary(tmp_path, capsys):
    path = tmp_path / "results.csv"
    pd.DataFrame([row("S01", [1] * 7, [4, 2] * 5, "yes", 1)]).to_csv(path, index=False)
    assert su.main(path) == 0
    out = capsys.readouterr().out
    assert "People tested: 1  (target is 8+)" in out and "SUS average: 75.0" in out
    assert su.main(TEMPLATE) == 1
