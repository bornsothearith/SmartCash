"""SCG-63: the Free vs Premium table in the docs matches smartcash/plans.py."""
from pathlib import Path

from smartcash import plans

DOC = Path(__file__).resolve().parents[1] / "docs" / "plans-free-vs-premium.md"


def doc_rows():
    rows = {}
    for line in DOC.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 5 and cells[3].startswith("SCG-"):
            rows[cells[0]] = cells
    return rows


def test_doc_lists_every_plan_feature_with_the_same_rules():
    rows = doc_rows()
    assert set(rows) == {f[0] for f in plans.FEATURES}
    for feature, free, premium, ticket, built in plans.FEATURES:
        _, doc_free, doc_premium, doc_ticket, doc_built = rows[feature]
        assert (doc_free, doc_premium, doc_ticket) == (free, premium, ticket), feature
        assert doc_built.startswith("Yes") == built, feature


def test_doc_budget_limit_matches_code():
    assert f"| Budgets per month | {plans.FREE_BUDGET_LIMIT} | No limit |" in DOC.read_text(
        encoding="utf-8")
