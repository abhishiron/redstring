import json

from redstring.claims import Claim, Entity
from redstring.grounding import context_window, evidence_for, find_span, partition
from redstring.schema import load_schema

TEXT = ("Microsoft agreed to buy Activision Blizzard in January 2022. The deal was worth $68.7 billion.\n\n"
        "Regulators in the UK  blocked\nit at first. Satya Nadella called the approval a big win.")


def mk(quote, s=("Microsoft", "organisation"), o=("Activision Blizzard", "organisation"), rel="acquired", aliases=()):
    return Claim(subject=Entity(name=s[0], type=s[1], aliases=aliases), relation=rel,
                 object=Entity(name=o[0], type=o[1]), evidence=evidence_for("d1", TEXT, quote),
                 confidence=0.8, prompt_version="v", model="m")


def test_find_span_is_exact_up_to_whitespace():
    assert find_span(TEXT, "worth $68.7 billion") == (TEXT.index("worth"), TEXT.index("billion") + 7)
    s, e = find_span(TEXT, "Regulators in the UK blocked it at first.")  # double space and newline in source
    assert TEXT[s:e] == "Regulators in the UK  blocked\nit at first."
    assert find_span(TEXT, "Regulators in the UK stopped it") is None  # one word changed
    assert find_span(TEXT, "microsoft agreed") is None  # case matters
    assert find_span(TEXT, "Microsoft", lo=10) is None  # outside the search window
    assert evidence_for("d1", TEXT, "   ") is None


def test_context_window_is_span_plus_neighbour_sentences():
    s = TEXT.index("The deal")
    w = context_window(TEXT, s, s + 8)
    assert w.startswith("Microsoft agreed") and "Regulators" in w and "Nadella" not in w


def test_grounded_claim_kept():
    kept, rejected = partition([mk("Microsoft agreed to buy Activision Blizzard")], {"d1": TEXT}, load_schema("news"))
    assert len(kept) == 1 and rejected == []


def test_entity_in_adjacent_sentence_is_enough_but_two_away_is_not():
    near = mk("The deal was worth $68.7 billion.", o=("$68.7 billion", "money"), rel="announced")
    far = mk("Satya Nadella called the approval a big win.", s=("Activision Blizzard", "organisation"),
             o=("Satya Nadella", "person"), rel="stated")
    kept, rejected = partition([near, far], {"d1": TEXT})
    assert kept == [near]
    assert rejected[0]["reason"] == "subject_not_in_context"


def test_rejections_carry_reasons_and_are_logged(tmp_path):
    good = mk("Microsoft agreed to buy Activision Blizzard")
    alias_ok = mk("Microsoft agreed to buy Activision Blizzard", s=("Microsoft Corp", "organisation"),
                  aliases=("Microsoft",))
    no_object = mk("Microsoft agreed to buy Activision Blizzard", o=("Nintendo", "organisation"))
    bad_type = mk("Microsoft agreed to buy Activision Blizzard", o=("Activision Blizzard", "place"))
    tampered = good.model_copy(update={"evidence": good.evidence.model_copy(update={"start": 1, "end": 44})})
    other_doc = good.model_copy(update={"evidence": good.evidence.model_copy(update={"doc_id": "d2"})})
    log = tmp_path / "rejected.jsonl"
    kept, rejected = partition([good, alias_ok, no_object, bad_type, tampered, other_doc], {"d1": TEXT},
                               load_schema("news"), log_path=log)
    assert kept == [good, alias_ok]
    assert [r["reason"] for r in rejected] == ["object_not_in_context", "type_not_allowed:object:place",
                                               "span_mismatch", "unknown_document"]
    lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert [x["reason"] for x in lines] == [r["reason"] for r in rejected] and "claim" in lines[0]


def test_whole_word_match_only():
    c = mk("Microsoft agreed to buy Activision Blizzard", s=("Micro", "organisation"))
    assert partition([c], {"d1": TEXT})[1][0]["reason"] == "subject_not_in_context"
