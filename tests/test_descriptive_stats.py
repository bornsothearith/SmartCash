import pytest

from smartcash import descriptive_stats, synthetic


def test_synthetic_descriptive_tables():
    rows = synthetic.normal_rows(80, seed=4)
    frame = descriptive_stats.prepare_synthetic(rows)
    categories, participants, shares = descriptive_stats.descriptive_tables(frame)
    assert {"mean", "median", "iqr"} <= set(categories)
    assert {"mean", "median", "iqr"} <= set(participants)
    assert shares.share_percent.sum() == pytest.approx(100, abs=.1)
    assert set(frame.source) == {"synthetic"}


def test_real_or_unlabelled_rows_are_refused():
    with pytest.raises(ValueError, match="only rows"):
        descriptive_stats.prepare_synthetic([{"source": "real"}])
