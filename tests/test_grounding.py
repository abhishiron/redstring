import json

import pytest

from redstring.claims import Claim, Entity
from redstring.grounding import evidence_at, partition, sentence_spans
from redstring.schema import load_schema

TEXT = ("Microsoft agreed to buy Activision Blizzard in January 2022. The deal was worth $68.7 billion.\n\n"
        "Regulators in the U.K. blocked\nit at first. Satya Nadella called the approval a big win for Microsoft. "
        "Mizzou looks to improve on an impressive start. Later, Nadella said Activision would stay independent.")
NEWS = load_schema("news")


def mk(sentence, s=("Microsoft", "org"), o=("Activision Blizzard", "org"), rel="acquired", aliases=(), **kw):
    start = TEXT.index(sentence)  # test helper only: production evidence comes from sentence ids
    return Claim(subject=Entity(name=s[0], type=s[1], aliases=aliases), relation=rel,
                 object=Entity(name=o[0], type=o[1]), evidence=evidence_at("d1", TEXT, start, start + len(sentence)),
                 confidence=0.8, prompt_version="v", model="m", **kw)


def test_sentence_spans_keep_initials_and_decimals():
    got = [TEXT[a:b] for a, b in sentence_spans(TEXT)]
    assert got == ["Microsoft agreed to buy Activision Blizzard in January 2022.", "The deal was worth $68.7 billion.",
                   "Regulators in the U.K. blocked", "it at first.", "Satya Nadella called the approval a big win for Microsoft.",
                   "Mizzou looks to improve on an impressive start.",
                   "Later, Nadella said Activision would stay independent."]
    lo = TEXT.index("The deal")
    assert [TEXT[a:b] for a, b in sentence_spans(TEXT, lo, lo + 33)] == ["The deal was worth $68.7 billion."]


def test_evidence_is_built_from_offsets():
    ev = evidence_at("d1", TEXT, 0, 9)
    assert (ev.text, ev.start, ev.end) == ("Microsoft", 0, 9) and len(ev.sha256) == 64


def test_grounded_claim_kept():
    kept, rejected = partition([mk("Microsoft agreed to buy Activision Blizzard")], {"d1": TEXT}, NEWS)
    assert len(kept) == 1 and rejected == []


def test_one_entity_in_evidence_the_other_anywhere_in_document():
    far = mk("Satya Nadella called the approval a big win for Microsoft.", s=("Activision Blizzard", "org"),
             o=("Satya Nadella", "person"))  # Activision Blizzard is named four sentences earlier: kept
    neither = mk("The deal was worth $68.7 billion.", s=("Activision Blizzard", "org"), o=("Satya Nadella", "person"))
    absent = mk("The deal was worth $68.7 billion.", s=("Nintendo", "org"), o=("$68.7 billion", "money"),
                rel="announced")
    kept, rejected = partition([far, neither, absent], {"d1": TEXT})
    assert kept == [far]
    assert [r["reason"] for r in rejected] == ["no_entity_in_evidence", "subject_not_in_document"]


def test_tokenised_text_matches_written_names_and_dates():
    text = "Laurence Massillon Keitt ( October 4 , 1824 – June 2 , 1864 ) was a planter from The Legend of Zelda : The Minish Cap ."
    c = Claim(subject=Entity(name="Laurence Massillon Keitt", type="person"), relation="acquired",
              object=Entity(name="The Legend of Zelda: The Minish Cap", type="product"),
              properties={"date": "October 4, 1824"}, evidence=evidence_at("d", text, 0, len(text)),
              confidence=0.9, prompt_version="v", model="m")
    assert partition([c], {"d": text})[0] == [c]


def test_per_outlet_is_an_attribution_cue():
    text = "Google pays Apple 36 percent of search revenue, per The Information."
    c = Claim(subject=Entity(name="The Information", type="org"), relation="reported",
              object=Entity(name="Google", type="org"), properties={"content": "Google pays Apple 36 percent"},
              evidence=evidence_at("d", text, 0, len(text)), confidence=0.9, prompt_version="v", model="m")
    assert partition([c], {"d": text}, NEWS)[0] == [c]
    no_cue = "Growth was 5 per cent at Google."
    c2 = c.model_copy(update={"evidence": evidence_at("d", no_cue, 0, len(no_cue))})
    assert partition([c2], {"d": no_cue}, NEWS)[1][0]["reason"] == "speaker_not_in_evidence"


@pytest.mark.parametrize("claim, reason", [
    (mk("Satya Nadella called the approval a big win for Microsoft.", s=("Satya Nadella", "person"), o=("Microsoft", "org"),
        rel="stated", properties={"content": "x"}), None),  # speaker named + attribution cue in the evidence sentence
    (mk("The deal was worth $68.7 billion.", s=("Satya Nadella", "person"), o=("Microsoft", "org"), rel="stated"),
     "speaker_not_in_evidence"),  # speaker only in a neighbouring sentence
    (mk("Mizzou looks to improve on an impressive start.", s=("Mizzou", "org"), o=("Mizzou", "org"), rel="stated"),
     "same_entity"),
    (mk("Mizzou looks to improve on an impressive start.", s=("Mizzou", "org"), o=("Satya Nadella", "person"),
        rel="stated"), "no_attribution_cue"),  # writer's voice, not Mizzou's claim
    (mk("Later, Nadella said Activision would stay independent.", s=("Satya Nadella", "person"),
        o=("Activision", "org"), rel="stated", properties={"content": "x"}), None),  # a person may be named by surname only
    (mk("Later, Nadella said Activision would stay independent.", s=("Satya Nadella", "person"),
        o=("independent", "org"), rel="stated"), "entity_not_named:object"),
])
def test_attribution(claim, reason):
    _, rejected = partition([claim], {"d1": TEXT}, NEWS)
    assert (rejected[0]["reason"] if rejected else None) == reason


def test_objects_must_be_entities_not_clauses():
    c = mk("The deal was worth $68.7 billion.", o=("the deal was worth $68.7 billion", "money"), rel="announced")
    assert partition([c], {"d1": TEXT}, NEWS)[1][0]["reason"] == "entity_is_clause:object"
    from redstring.schema import is_clause
    assert not is_clause("Will Smith") and not is_clause("May Mobility") and is_clause("Apple will buy it")


def test_person_found_by_first_name_case_sensitively():
    def said(text):
        return Claim(subject=Entity(name="Will Smith", type="person"), relation="stated",
                     object=Entity(name="Jada", type="person"), properties={"content": "resilient"}, evidence=evidence_at("d", text, 0, len(text)),
                     confidence=0.9, prompt_version="v", model="m")
    ok, bad = "Will said Jada was resilient.", "They will say Jada was resilient."
    assert partition([said(ok)], {"d": ok}, NEWS)[0]
    assert partition([said(bad)], {"d": bad}, NEWS)[1][0]["reason"] == "speaker_not_in_evidence"


def test_properties_as_written_must_be_in_the_evidence():
    s = "Microsoft agreed to buy Activision Blizzard in January 2022."
    ok = mk(s, properties={"date": "January 2022"})
    wrong = mk(s, properties={"amount": "$68.7 billion"})  # true, but stated in the next sentence
    kept, rejected = partition([ok, wrong], {"d1": TEXT}, NEWS)
    assert kept == [ok] and rejected[0]["reason"] == "property_not_in_evidence:amount"


def test_status_and_edge_policy():
    assert mk("Microsoft agreed to buy Activision Blizzard").is_edge
    assert not mk("Microsoft agreed to buy Activision Blizzard", status="in_talks").is_edge
    with pytest.raises(ValueError):
        mk("Microsoft agreed to buy Activision Blizzard", status="rumoured")


def test_rejections_carry_reasons_and_are_logged(tmp_path):
    good = mk("Microsoft agreed to buy Activision Blizzard")
    alias_ok = mk("Microsoft agreed to buy Activision Blizzard", s=("Microsoft Corp", "org"),
                  aliases=("Microsoft",))
    no_object = mk("Microsoft agreed to buy Activision Blizzard", o=("Nintendo", "org"))
    bad_type = mk("Microsoft agreed to buy Activision Blizzard", o=("Activision Blizzard", "place"))
    tampered = good.model_copy(update={"evidence": good.evidence.model_copy(update={"start": 1, "end": 44})})
    other_doc = good.model_copy(update={"evidence": good.evidence.model_copy(update={"doc_id": "d2"})})
    log = tmp_path / "rejected.jsonl"
    kept, rejected = partition([good, alias_ok, no_object, bad_type, tampered, other_doc], {"d1": TEXT},
                               NEWS, log_path=log)
    assert kept == [good, alias_ok]
    assert [r["reason"] for r in rejected] == ["object_not_in_document", "type_not_allowed:object:place",
                                               "span_mismatch", "unknown_document"]
    lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert [x["reason"] for x in lines] == [r["reason"] for r in rejected] and "claim" in lines[0]


def test_whole_word_match_only():
    c = mk("Microsoft agreed to buy Activision Blizzard", s=("Micro", "org"))
    assert partition([c], {"d1": TEXT})[1][0]["reason"] == "subject_not_in_document"


REDOCRED = load_schema("redocred")
STRICT = NEWS.model_copy(update={"grounding": "strict"})  # news runs loose; strict stays available as an option
LIST = ("Bad Times at the El Royale (2018)\n\nA hotel with a past hosts seven strangers on one stormy night.\n\n"
        "Rentable on Amazon, Vudu, YouTube\n\nSunset Boulevard (1950)\n\nRentable on Amazon, Vudu, YouTube")


def listing(title, line_no=0):
    s, e = sentence_spans(LIST)[line_no] if line_no else (0, 0)
    return Claim(subject=Entity(name=title, type="product"), relation="available_on",
                 object=Entity(name="YouTube", type="org"), evidence=evidence_at("d", LIST, s, e),
                 confidence=0.9, prompt_version="v", model="m")


def test_strict_grounding_rejects_list_lines_without_the_title():
    # real case: the evidence line names the services, the film title sits two lines up
    c = listing("Bad Times at the El Royale", line_no=2)
    assert c.evidence.text == "Rentable on Amazon, Vudu, YouTube"
    assert partition([c], {"d": LIST}, STRICT)[1][0]["reason"] == "subject_not_in_context"
    rd = c.model_copy(update={"relation": "publisher", "subject": Entity(name="Bad Times at the El Royale", type="misc")})
    assert partition([rd], {"d": LIST}, REDOCRED)[0] == [rd]  # loose: title elsewhere in the document is enough
    near = listing("Sunset Boulevard", line_no=4)  # title on the line just before: within the window
    assert partition([near], {"d": LIST}, STRICT)[0] == [near]


def test_strict_grounding_keeps_same_sentence_claims_and_loose_is_unchanged():
    text = "Wheels on Meals is available to stream for free with ads on Plex and FreeVee."
    c = Claim(subject=Entity(name="Wheels on Meals", type="product"), relation="available_on",
              object=Entity(name="FreeVee", type="org"), evidence=evidence_at("d", text, 0, len(text)),
              confidence=0.9, prompt_version="v", model="m")
    assert partition([c], {"d": text}, STRICT)[0] == [c]
    assert NEWS.grounding == REDOCRED.grounding == "loose"
    far = mk("Satya Nadella called the approval a big win for Microsoft.", s=("Satya Nadella", "person"),
             o=("Activision Blizzard", "org"), rel="works_for")  # object four sentences away
    assert partition([far], {"d1": TEXT}, STRICT)[1][0]["reason"] == "object_not_in_context"
    assert partition([far], {"d1": TEXT}, NEWS)[0] == [far]
    rd = far.model_copy(update={"relation": "employer"})
    assert partition([rd], {"d1": TEXT}, REDOCRED)[0] == [rd]


def test_grounding_distance():
    from redstring.grounding import grounding_distance
    same = mk("Microsoft agreed to buy Activision Blizzard")
    adjacent = mk("The deal was worth $68.7 billion.", o=("$68.7 billion", "money"), rel="announced")  # Microsoft one sentence up
    far = mk("Satya Nadella called the approval a big win for Microsoft.", s=("Satya Nadella", "person"),
             o=("Activision Blizzard", "org"), rel="works_for")
    assert [grounding_distance(c, TEXT) for c in (same, adjacent, far)] == ["same_sentence", "adjacent", "document"]
    assert grounding_distance(listing("Bad Times at the El Royale", line_no=2), LIST) == "document"
    assert grounding_distance(listing("Sunset Boulevard", line_no=4), LIST) == "adjacent"
