"""Phase 7 helpers (docs/phase7_design.md): failure attribution, McNemar, bootstrap, oracle context, split guard."""
import numpy as np
import pytest

from research.phase7 import TEST_COUNTS, attribute, check_counts, ci, mcnemar, mcnemar_p, oracle_parts, resamples


def row(**kw):
    base = {"correct": False, "pred": "Yes", "type": "comparison_query", "refused": False,
            "gold_docs": [1, 2], "context_docs": [1, 2, 3]}
    return {**base, **kw}


def test_attribution_order():
    assert attribute(row(correct=True)) is None
    assert attribute(row(pred=None)) == "unparsed"
    assert attribute(row(type="null_query", gold_docs=[], context_docs=[5])) == "wrong_answer_on_null"
    assert attribute(row(context_docs=[1])) == "retrieval_miss_wrong_label"
    assert attribute(row(context_docs=None, refused=True, pred="Insufficient information.")) == "retrieval_miss_refused"
    assert attribute(row(refused=True, pred="Insufficient information.")) == "wrong_abstention"
    assert attribute(row()) == "reasoning_error"


def test_mcnemar():
    assert mcnemar_p(0, 0) == 1.0
    assert mcnemar_p(5, 5) == 1.0
    assert abs(mcnemar_p(42, 8) - 1.2e-6) < 1e-6  # Phase 6: ask vs C1 on the dev 200
    m = mcnemar([True, True, False, False], [False, True, True, False])
    assert (m["only_first"], m["only_second"]) == (1, 1)


def test_bootstrap_paired_and_constant():
    idx = resamples(50, reps=500)
    assert idx.shape == (500, 50) and (resamples(50, reps=500) == idx).all()
    assert ci(np.ones(50), idx) == [1.0, 1.0]
    lo, hi = ci(np.array([0.0, 1.0] * 25), idx)
    assert lo < 0.5 < hi


def test_oracle_parts_use_label_format():
    ev = [{"source": "TechCrunch", "published_at": "2023-10-07T12:00:00+00:00", "title": "T", "fact": "A fact."}]
    assert oracle_parts(ev) == ["[1] Source: TechCrunch | Published: 2023-10-07 | Title: T\nA fact."]


def test_split_counts_guard():
    check_counts(dict(TEST_COUNTS))
    with pytest.raises(SystemExit):
        check_counts({**TEST_COUNTS, "null_query": 210})
    assert sum(TEST_COUNTS.values()) == 1789
