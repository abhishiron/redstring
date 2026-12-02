from redstring.evaluate import bootstrap_ci, is_refusal, normalize, score
from redstring.vector import CHUNK_WORDS, OVERLAP, chunk


def test_normalize():
    assert normalize("The Google.") == "google"
    assert normalize("True") == normalize("Yes") == "yes"
    assert normalize("no") == normalize("False") == "no"
    assert is_refusal("insufficient information") and not is_refusal("No")


def test_bootstrap_ci_brackets_mean():
    lo, hi = bootstrap_ci([1.0] * 30 + [0.0] * 70)
    assert lo < 0.3 < hi
    assert bootstrap_ci([1.0] * 10) == (1.0, 1.0)


def test_score():
    rows = [{"type": "comparison_query", "gold": "Yes", "pred": "yes", "tokens": 10},
            {"type": "comparison_query", "gold": "no", "pred": "Insufficient information.", "tokens": 30},
            {"type": "null_query", "gold": "Insufficient information.", "pred": "Insufficient information", "tokens": 20}]
    s = score(rows)
    assert s["comparison_query"]["acc"] == 0.5 and s["null_query"]["acc"] == 1.0
    assert s["false_refusal_rate"] == 0.5 and s["tokens_per_question"] == 20


def test_chunk_covers_every_word_with_overlap():
    body = " ".join(map(str, range(450)))
    cs = chunk([{"body": body, "title": "t", "source": "s", "published_at": "d"}])
    words = [w for c in cs for w in c["text"].split()]
    assert set(words) == set(body.split())
    assert cs[1]["text"].split()[0] == str(CHUNK_WORDS - OVERLAP)
    assert len(chunk([{"body": "", "title": "t", "source": "s", "published_at": "d"}])) == 1
