import pytest

from redstring.evaluate import (CONTEXT_TOKENS, _est_tokens, bootstrap_ci, build_context, is_refusal, normalize,
                                parse_answer, score)
from redstring.vector import CHUNK_WORDS, OVERLAP, chunk

# Every distinct gold answer found on dev for comparison / temporal / null (step 2 listing).
YES_GOLD = ["Yes", "True", "Agree", "Align", "Similar", "Consistently", "Consistent", "Agreement", "Consistency"]
NO_GOLD = ["no", "No", "Different aspects"]
OPTION_GOLD = ["superior", "Before", "Unsuccessful", "Larger", "TalkSport", "TechCrunch", "Sony WF-1000XM5 earbuds"]


@pytest.mark.parametrize("gold", YES_GOLD)
def test_yes_formats(gold):
    assert normalize(gold) == normalize("yes") == "yes"


@pytest.mark.parametrize("gold", NO_GOLD)
def test_no_formats(gold):
    assert normalize(gold) == normalize("False") == "no"


@pytest.mark.parametrize("gold", OPTION_GOLD)
def test_option_and_entity_formats_stay_distinct_labels(gold):
    assert normalize(gold) not in ("yes", "no", "insufficient", "")
    assert normalize(gold.upper() + ".") == normalize(gold)


def test_null_formats():
    for variant in ["Insufficient information.", "insufficient information", "Insufficient information to answer.",
                    "Not enough information", "I don't know"]:
        assert normalize(variant) == "insufficient" and is_refusal(variant)
    assert not is_refusal("No")


def test_inference_entity_formats():
    assert normalize("The European Commission.") == normalize("The European Commission") == "european commission"
    assert normalize("The All Blacks (New Zealand national rugby team)") == normalize("All Blacks") == "all blacks"
    assert normalize("Sportsbooks.") == normalize("Sportsbooks") == "sportsbooks"
    assert normalize("Sam Bankman-Fried") == normalize("sam bankman fried")
    assert normalize("Google") != normalize("Alphabet")


@pytest.mark.parametrize("raw,expected", [
    ("Yes", "Yes"), ("No.", "No"), (" **Sam Altman** ", "Sam Altman"), ("Insufficient information.", "Insufficient information"),
    ("Different aspects", "Different aspects"),
    ("", None), (None, None), ("Yes\nbecause the article says so", None), ("\n\n", None),
    ("The article suggests that the two sources report broadly similar findings overall", None),
])
def test_parse_answer_is_strict(raw, expected):
    assert parse_answer(raw) == expected


def test_bootstrap_ci_brackets_mean():
    lo, hi = bootstrap_ci([1.0] * 30 + [0.0] * 70)
    assert lo < 0.3 < hi
    assert bootstrap_ci([1.0] * 10) == (1.0, 1.0)


def test_score_counts_unparsed_as_wrong_and_refusals():
    rows = [{"type": "comparison_query", "gold": "Yes", "pred": "yes", "tokens": 10, "prompt_tokens": 8},
            {"type": "comparison_query", "gold": "no", "pred": "Insufficient information", "tokens": 30, "prompt_tokens": 20},
            {"type": "comparison_query", "gold": "no", "pred": None, "tokens": 20, "prompt_tokens": 20},
            {"type": "null_query", "gold": "Insufficient information.", "pred": "Insufficient information", "tokens": 20,
             "prompt_tokens": 12}]
    s = score(rows)
    assert s["comparison_query"]["acc"] == pytest.approx(1 / 3) and s["null_query"]["acc"] == 1.0
    assert s["false_refusal_rate"] == pytest.approx(1 / 3) and s["unparsed"] == 1
    assert s["tokens_per_question"] == 20 and s["prompt_tokens_per_question"] == 15


def test_context_stays_within_budget_and_keeps_rank_order():
    chunks = [{"source": "S", "published_at": "2023-01-01T00:00", "title": f"T{i}", "text": f"w{i} " * 100} for i in range(10)]
    ctx = build_context(chunks)
    assert _est_tokens(ctx) <= CONTEXT_TOKENS + 10  # +10: the blank-line separators
    assert ctx.startswith("[1]") and "T0" in ctx and "T9" not in ctx
    assert len(ctx.split("\n\n")) >= 3


def test_chunk_covers_every_word_with_overlap():
    body = " ".join(map(str, range(450)))
    cs = chunk([{"body": body, "title": "t", "source": "s", "published_at": "d"}])
    words = [w for c in cs for w in c["text"].split()]
    assert set(words) == set(body.split())
    assert cs[1]["text"].split()[0] == str(CHUNK_WORDS - OVERLAP)
    assert len(chunk([{"body": "", "title": "t", "source": "s", "published_at": "d"}])) == 1
