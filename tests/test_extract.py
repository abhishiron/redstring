"""Extraction without network: prompt, sentence numbering, strict schema, claim building, routing with a fake complete()."""
import json

import pytest

import redstring.extract as ex
from redstring.chunking import chunk_text
from redstring.redocred import eval_docs
from redstring.schema import load_schema

NEWS = load_schema("news")
TEXT = ("Apple chief executive Tim Cook said on Monday that the Vision Pro will cost $3,499. "
        "The headset goes on sale in the U.S. next year. Mozilla Senior Director of Content Carolyn O'Hara joined.")
CHUNK = chunk_text("7", TEXT)
TEXTS = {"7": TEXT}
META = {"7": {"source": "The Verge", "published": "2023-10-05"}}
USER, SENTS = ex.number_sentences(CHUNK, TEXTS, META)


def ent(n, t):
    return {"n": n, "t": t, "a": []}


def item(e=(1,), s=("Tim Cook", "person"), r="ceo_of", o=("Apple", "org"), st="asserted", p=()):
    return {"e": list(e), "s": ent(*s), "r": r, "o": ent(*o), "status": st, "p": [{"k": k, "v": v} for k, v in p], "k": 0.9}


def test_prompt_is_compact_with_one_line_per_relation():
    text = ex.system_prompt(NEWS)
    assert 450 <= ex.prompt_tokens(NEWS) <= 620  # "about 600"
    assert "located_in (org|event|person|place>place): " in text and "ceo_of (person>org): " in text
    assert "reported_by_other" in text and "job titles go in role" in text and "\"e\":[n]" in text
    rd = ex.system_prompt(load_schema("redocred"), "Wikipedia articles")
    assert "country_of_citizenship" in rd and ex.prompt_tokens(load_schema("redocred"), "Wikipedia articles") < 900
    assert "record_label: album, song or musician > label" in rd  # direction hints for confused relations
    assert "be exhaustive" in ex.system_prompt(NEWS, exhaustive=True) and "be exhaustive" not in text


def test_sentences_are_numbered_with_doc_attrs():
    assert USER.splitlines()[0] == '<doc source="The Verge" published="2023-10-05">'
    assert "[2] The headset goes on sale in the U.S. next year." in USER
    assert [TEXT[s:e] for _, s, e in SENTS][2].startswith("Mozilla Senior Director")


def test_strict_schema_enums_come_from_schema_config():
    js = ex.response_format(NEWS)["json_schema"]
    claim = js["schema"]["properties"]["c"]["items"]
    assert js["strict"] and claim["properties"]["r"]["enum"] == list(NEWS.relations)
    assert claim["properties"]["s"]["properties"]["t"]["enum"] == list(NEWS.entity_types)
    assert "reported_by_other" in claim["properties"]["status"]["enum"]


@pytest.mark.parametrize("reply, n", [
    ('{"c":[]}', 0), ('```json\n{"c":[{"e":[1]}]}\n```', 1), ("not json", None), ('{"claims":[]}', None), (None, None),
])
def test_parse_reply(reply, n):
    got = ex.parse_reply(reply)
    assert (None if got is None else len(got)) == n


def test_build_claims_from_sentence_ids():
    items = [
        item(p=[("role", "chief executive"), ("date", "Monday")]),
        item(s=("Vision Pro", "product"), r="has_record", o=("$3,499", "money")),
        item(e=(3,), s=("Carolyn O'Hara", "person"), r="works_for", o=("Mozilla", "org"),
             p=[("role", "Senior Director of Content")]),
        item(e=(1, 2), st="planned", s=("Apple", "org"), r="released", o=("Vision Pro", "product")),
        item(e=(9,)),  # no such sentence
        item(e=(1,), r="ceo_of", o=("Apple", "place")),  # type table: ceo_of needs an org object
        item(s=("Vision Pro", "product"), r="has_record", o=("the Vision Pro will cost $3,499", "money")),  # clause
        item(e=(2,)),  # neither Tim Cook nor Apple is named in sentence 2
        item(st="rumoured"),  # not a status
    ]
    kept, rejected = ex.build_claims(items, SENTS, TEXTS, META, NEWS, "openai/gpt-oss-120b")
    assert [c.relation for c in kept] == ["ceo_of", "has_record", "works_for", "released"]
    assert [c.grounding_distance for c in kept] == ["same_sentence", "same_sentence", "same_sentence", "same_sentence"]
    c = kept[0]
    assert (c.evidence.doc_id, c.evidence.start, c.evidence.text) == ("7", 0, TEXT[SENTS[0][1]:SENTS[0][2]])
    assert c.properties["role_canonical"] == "CEO" and c.properties["date_iso"] == "2023-10-02"
    assert kept[1].object.normalized == "3499.00 USD"
    assert kept[2].properties == {"role": "Senior Director of Content", "role_canonical": "director"}
    assert kept[3].status == "planned" and not kept[3].is_edge and kept[3].evidence.end == SENTS[1][2]
    assert [r["reason"] for r in rejected] == ["bad_sentence_id", "type_not_allowed:object:place",
                                               "entity_is_clause:object", "no_entity_in_evidence",
                                               "invalid_claim:ValidationError"]


def test_evidence_limits():
    sents = SENTS + [("8", 0, 5)]
    kept, rejected = ex.build_claims([item(e=(1, 4)), item(e=(3, 4))], sents, TEXTS, META, NEWS, "m")
    assert [r["reason"] for r in rejected] == ["evidence_too_long", "evidence_cross_doc"]


@pytest.fixture
def fake(monkeypatch):
    """Replace complete() with scripted replies per task; record the calls."""
    calls, replies = [], {}

    def complete(task, msgs, pv, chunk_hash=None, provider=None, **params):
        calls.append({"task": task, "params": params, "provider": provider, "attempt": chunk_hash.rsplit(":", 1)[1]})
        text = replies[task].pop(0)
        return {"text": text, "backend_model": {"extract_small": "openai/gpt-oss-20b",
                                                "extract": "openai/gpt-oss-120b"}[task],
                "usage": {"prompt_tokens": 1}, "cached": False}

    monkeypatch.setattr(ex, "complete", complete)
    return calls, replies


def reply(*items):
    return json.dumps({"c": list(items)})


def test_default_is_120b_only(fake, monkeypatch):
    calls, replies = fake
    replies["extract"] = [reply(item())]
    out = ex.extract_pack(CHUNK, TEXTS, META, NEWS, provider="wandb")
    assert [c["task"] for c in calls] == ["extract"] and calls[0]["provider"] == "wandb"
    assert [c.model for c in out["claims"]] == ["openai/gpt-oss-120b"]
    p = calls[0]["params"]
    assert "response_format" not in p and p["reasoning_effort"] == "medium" and p["temperature"] == 0
    monkeypatch.setattr(ex, "STRICT_SCHEMA", True)
    replies["extract"] = [reply()]
    ex.extract_pack(CHUNK, TEXTS, META, NEWS)
    assert calls[-1]["params"]["response_format"]["json_schema"]["strict"]


def test_small_model_routing_behind_flag(fake, monkeypatch):
    calls, replies = fake
    monkeypatch.setattr(ex, "ROUTE_SMALL", True)
    replies["extract_small"] = ["oops", reply(item(e=(9,)), item(e=(9,)), item())]
    replies["extract"] = [reply(item()), reply(item())]
    out = ex.extract_pack(CHUNK, TEXTS, META, NEWS)  # bad JSON -> 120b
    assert [c["task"] for c in calls] == ["extract_small", "extract"]
    assert out["claims"][0].model == "openai/gpt-oss-120b"
    calls.clear()
    out = ex.extract_pack(CHUNK, TEXTS, META, NEWS)  # 2 of 3 rejected -> 120b
    assert [c["task"] for c in calls] == ["extract_small", "extract"] and out["calls"][0]["n_kept"] == 1


def test_two_pass_lists_entities_then_extracts_with_them(fake, monkeypatch):
    calls, replies = fake
    seen = []
    orig = ex._call
    monkeypatch.setattr(ex, "_call", lambda task, system, user, *a: seen.append((system, user)) or orig(task, system, user, *a))
    replies["extract"] = ['{"m":[{"n":"Tim Cook","t":"person","a":["Cook"]},{"n":"Apple","t":"org","a":[]}]}',
                          reply(item())]
    out = ex.extract_pack(CHUNK, TEXTS, META, NEWS, two_pass=True)
    assert [c["task"] for c in out["calls"]] == ["entities", "extract"] and out["calls"][0]["n_items"] == 2
    assert seen[0][0].startswith("List every entity") and "Entities:\n- Tim Cook (person; Cook)\n- Apple (org)" in seen[1][1]
    assert "be exhaustive" in seen[1][0] and len(out["claims"]) == 1


def test_last_model_retries_json_once_then_pack_fails(fake):
    calls, replies = fake
    replies["extract"] = ["bad", "still bad"]
    out = ex.extract_pack(CHUNK, TEXTS, META, NEWS)
    assert [(c["task"], c["attempt"]) for c in calls] == [("extract", "1"), ("extract", "2")]
    assert out["failed"] and out["claims"] == []


def test_redocred_eval_set_is_fixed():
    docs = [{"title": str(i)} for i in range(500)]
    a, b = eval_docs(docs), eval_docs(docs)
    assert a == b and len(a) == 50 and [int(d["title"]) for d in a] == sorted(int(d["title"]) for d in a)


# Real sentences from the extract-v2 review (results/phase2_measure_5articles_wandb_extract-v2.json, docs 237, 159, 26)
REVIEW = {
    "paid_total": "When Google’s search head Prabhakar Raghavan testified in court on October 28, he revealed that the tech "
                  "giant had paid $26.3 billion in 2021 to multiple browsers, phones and platforms, from companies including "
                  "Apple, Samsung and Mozilla, The Verge reports.",
    "paid_apple": "About $18 billion of that total amount went directly to Apple, according to a New York Times report "
                  "published earlier this month.",
    "bing": "These are exactly the arguments that other search engine companies, like DuckDuckGo, Brave or Microsoft’s "
            "Bing, make when they accuse Google of being anticompetitive by making deals with Apple and others.",
    "smith": "Will Smith has spoken out about his “tumultuous” relationship with his wife, Jada Pinkett Smith, while "
             "speaking to a crowd of fans in Baltimore, Maryland.",
    "feed": "For example, Mozilla is currently experimenting with a Discover feed that aims to surface engaging content.",
}
R_TEXT = "\n\n".join(REVIEW.values())
R_TEXTS = {"r": R_TEXT}
R_USER, R_SENTS = ex.number_sentences(chunk_text("r", R_TEXT), R_TEXTS, {})
R_ID = {k: 1 + next(i for i, (_, s, e) in enumerate(R_SENTS) if R_TEXT[s:e] == v) for k, v in REVIEW.items()}


def r_build(*items):
    return ex.build_claims(list(items), R_SENTS, R_TEXTS, {}, NEWS, "openai/gpt-oss-120b")


def test_amount_paid_to_several_recipients_is_a_shared_total():
    paid = [item(e=(R_ID["paid_total"],), s=("Google", "org"), r="paid", o=(o, "org"), p=[("amount", "$26.3 billion")],
                 st="reported_by_other") for o in ("Apple", "Samsung", "Mozilla")]
    kept, rejected = r_build(*paid)
    assert rejected == [] and len(kept) == 3
    for c in kept:  # the edge stays; no recipient carries the whole $26.3 billion as its own amount
        assert "amount" not in c.properties and "amount_value" not in c.properties
        assert c.properties["amount_total"] == "$26.3 billion" and c.properties["amount_scope"] == "shared"
    alone, _ = r_build(paid[0])  # one claim from the list sentence is still a share of a total
    assert alone[0].properties["amount_scope"] == "shared"
    own, _ = r_build(item(e=(R_ID["paid_apple"],), s=("Google", "org"), r="paid", o=("Apple", "org"),
                          p=[("amount", "$18 billion")], st="reported_by_other"))
    assert own[0].properties["amount"] == "$18 billion"  # one named recipient: the amount is its own


def test_possessive_owner_is_stripped_from_entity_names():
    kept, rejected = r_build(item(e=(R_ID["bing"],), s=("Microsoft’s Bing", "org"), r="accused_of", o=("Google", "org"),
                                  p=[("content", "anticompetitive deals with Apple")]))
    assert rejected == [] and kept[0].subject.name == "Bing" and "Microsoft’s Bing" in kept[0].subject.aliases
    from redstring.normalizers import strip_possessive
    assert strip_possessive("McDonald's") == "McDonald's" and strip_possessive("U.S. government’s antitrust trial") \
        == "U.S. government’s antitrust trial"


def test_stated_needs_content():
    smith = dict(e=(R_ID["smith"],), s=("Will Smith", "person"), r="stated", o=("Jada Pinkett Smith", "person"))
    kept, rejected = r_build(item(**smith), item(**smith, p=[("content", "their relationship is tumultuous")]))
    assert [r["reason"] for r in rejected] == ["content_missing"] and len(kept) == 1


def test_status_words_stay_out_of_relation():
    assert "never a status word" in ex.system_prompt(NEWS)
    _, rejected = r_build(item(e=(R_ID["feed"],), s=("Mozilla", "org"), r="testing", o=("Discover feed", "product")))
    assert rejected[0]["reason"] == "unknown_relation:testing"  # still caught in code if the model slips
    kept, _ = r_build(item(e=(R_ID["feed"],), s=("Mozilla", "org"), r="released", o=("Discover feed", "product"),
                           st="testing"))
    assert kept[0].status == "testing" and not kept[0].is_edge


@pytest.mark.parametrize("written, etype, name, role", [
    ("billionaire Elon Musk", "person", "Elon Musk", None),  # descriptor dropped
    ("Mozilla Senior Director of Content Carolyn O’Hara", "person", "Carolyn O’Hara", "Mozilla Senior Director of Content"),
    ("OpenAI CEO Sam Altman", "person", "Sam Altman", "OpenAI CEO"),
    ("The DOJ", "org", "DOJ", None),  # leading "The" dropped, kept as alias
    ("The FTC", "org", "FTC", None),
    ("iPhone 15", "product", "iPhone 15", None),
])
def test_entity_names_lose_titles_descriptors_and_the(written, etype, name, role):
    e, title = ex._entity({"n": written, "t": etype}, None)
    assert (e.name, title) == (name, role)
    assert written in e.aliases or written == name


def test_title_in_name_becomes_the_role():
    text = "Mozilla Senior Director of Content Carolyn O’Hara said publishers want more traffic."
    sents = [("d", 0, len(text))]
    it = {"e": [1], "s": {"n": "Mozilla Senior Director of Content Carolyn O’Hara", "t": "person", "a": []},
          "r": "works_for", "o": {"n": "Mozilla", "t": "org", "a": []}, "status": "asserted", "p": [], "k": 0.9}
    (c,), _ = ex.build_claims([it], sents, {"d": text}, {}, NEWS, "m")
    assert c.subject.name == "Carolyn O’Hara"
    assert c.properties["role"] == "Mozilla Senior Director of Content" and c.properties["role_canonical"] == "director"


NADELLA = ("Microsoft CEO Satya Nadella even said he was willing to spend $15 billion per year to get Bing into "
           "Apple’s default search, per The Information.")
BANNER = ("At another point during the event, Will referred to his union with Jada as a “sloppy public experiment in "
          "unconditional love,” according to the Baltimore Banner.")


def said(text, subject, obj, rel="stated", status="asserted"):
    sents = [("d", 0, len(text))]
    it = {"e": [1], "s": {"n": subject, "t": "org" if rel == "reported" else "person", "a": []}, "r": rel,
          "o": {"n": obj, "t": "person" if rel == "reported" else "product", "a": []}, "status": status,
          "p": [{"k": "content", "v": "x"}], "k": 0.9}
    kept, rejected = ex.build_claims([it], sents, {"d": text}, {}, NEWS, "m")
    assert kept, rejected
    return kept[0].status


def test_credited_source_makes_a_claim_reported_by_other():
    assert ex.credited_sources(NADELLA) == ["Information"]
    assert ex.credited_sources(BANNER) == ["Baltimore Banner"]
    assert ex.credited_sources("Reuters reported the deal. He reported late.") == ["Reuters"]
    assert ex.credited_sources("First reported by The Wall Street Journal.") == ["Wall Street Journal"]
    wsj = "First reported by The Wall Street Journal: SoFi will cut jobs."
    assert said(wsj, "The Wall Street Journal", "SoFi", rel="reported") == "asserted"
    assert said(NADELLA, "Satya Nadella", "Bing") == "reported_by_other"  # Nadella's words, as The Information has them
    assert said(BANNER, "Will Smith", "Jada") == "reported_by_other"
    assert said(BANNER, "Baltimore Banner", "Will Smith", rel="reported") == "asserted"  # the source is the subject
    assert said(NADELLA, "The Information", "Satya Nadella", rel="reported") == "asserted"
    assert said(NADELLA, "Satya Nadella", "Bing", status="planned") == "planned"  # more specific status kept
    no_cue = "Microsoft CEO Satya Nadella said he would spend $15 billion per year on Bing."
    assert said(no_cue, "Satya Nadella", "Bing") == "asserted"
