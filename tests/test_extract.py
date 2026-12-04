"""Extraction without network: prompt, parsing, claim building, and 20b -> 120b routing with a fake complete()."""
import json

import pytest

import redstring.extract as ex
from redstring.chunking import chunk_text
from redstring.redocred import eval_docs
from redstring.schema import load_schema

NEWS = load_schema("news")
TEXT = ("Apple chief executive Tim Cook said on Monday that the Vision Pro will cost $3,499. "
        "The headset goes on sale in the US next year.")
CHUNK = chunk_text("7", TEXT)
META = {"7": {"source": "The Verge", "published": "2023-10-05"}}


def item(q="Apple chief executive Tim Cook", s=("Tim Cook", "person"), r="ceo_of", o=("Apple", "org"), **kw):
    return {"d": 0, "s": [*s, []], "r": r, "o": [*o, []], "p": kw.get("p", {}), "q": q, "k": 0.9}


def test_prompt_is_compact_and_lists_schema():
    text = ex.system_prompt(NEWS)
    assert 350 <= ex.prompt_tokens(NEWS) <= 450
    assert "stated" in text and "available_on" in text and "<doc" in text  # schema + example
    assert '"q":quote' in text  # claim JSON format unchanged
    rd = ex.system_prompt(load_schema("redocred"), "Wikipedia articles")
    assert "country_of_citizenship" in rd and "sibling" in rd and '"r":"performer"' in rd
    assert 'source="The Verge" published="2023-10-05"' in ex.user_message(CHUNK, META)


@pytest.mark.parametrize("reply, n", [
    ('{"c":[]}', 0), ('```json\n{"c":[{"d":0}]}\n```', 1), ('Sure! {"c":[{"d":0},{"d":1}]} done', 2),
    ("not json", None), ('{"claims":[]}', None), ("", None), (None, None), ('{"c":{}}', None),
])
def test_parse_reply(reply, n):
    got = ex.parse_reply(reply)
    assert (None if got is None else len(got)) == n


def test_build_claims_grounds_normalises_and_rejects():
    items = [
        item(p={"role": "chief executive", "date": "Monday"}),
        item(q="the Vision Pro will cost $3,499", s=("Vision Pro", "product"), r="has_record", o=("$3,499", "money")),
        item(q="Tim Cook said Monday"),  # not verbatim
        item(r="likes"),  # not in schema
        {"d": 5, "q": "x"},  # bad doc index
    ]
    kept, rejected = ex.build_claims(items, CHUNK, {"7": TEXT}, META, NEWS, "openai/gpt-oss-20b")
    assert [c.relation for c in kept] == ["ceo_of", "has_record"]
    c = kept[0]
    assert c.model == "openai/gpt-oss-20b" and c.evidence.doc_id == "7" and c.evidence.start == 0
    assert c.properties["role_canonical"] == "CEO" and c.properties["date_iso"] == "2023-10-02"
    assert kept[1].object.normalized == "3499.00 USD"
    assert [r["reason"] for r in rejected] == ["quote_not_found", "unknown_relation:likes", "invalid_claim:IndexError"]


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


def test_small_model_kept_when_grounding_ok(fake):
    calls, replies = fake
    replies["extract_small"] = [reply(item(), item(q="Tim Cook said Monday"))]  # 1 of 2 fails: not more than half
    out = ex.extract_pack(CHUNK, {"7": TEXT}, META, NEWS)
    assert [c["task"] for c in calls] == ["extract_small"] and not out["failed"]
    assert [c.model for c in out["claims"]] == ["openai/gpt-oss-20b"]
    assert calls[0]["params"] == {"temperature": 0, "reasoning_effort": "low", "max_completion_tokens": 6000}
    assert calls[0]["provider"] == "groq"


def test_routes_to_large_on_bad_json_or_grounding(fake):
    calls, replies = fake
    replies["extract_small"] = ["oops", reply(item(q="nope"), item(q="no"), item())]
    replies["extract"] = [reply(item()), reply(item())]
    out = ex.extract_pack(CHUNK, {"7": TEXT}, META, NEWS)  # bad JSON -> 120b
    assert [c["task"] for c in calls] == ["extract_small", "extract"]
    assert out["claims"][0].model == "openai/gpt-oss-120b"
    calls.clear()
    out = ex.extract_pack(CHUNK, {"7": TEXT}, META, NEWS)  # 2 of 3 ungrounded -> 120b
    assert [c["task"] for c in calls] == ["extract_small", "extract"] and out["calls"][0]["n_kept"] == 1
    assert [c.model for c in out["claims"]] == ["openai/gpt-oss-120b"]


def test_large_model_retries_json_once_then_pack_fails(fake):
    calls, replies = fake
    replies["extract_small"] = ["bad"]
    replies["extract"] = ["bad", "still bad"]
    out = ex.extract_pack(CHUNK, {"7": TEXT}, META, NEWS)
    assert [(c["task"], c["attempt"]) for c in calls] == [("extract_small", "1"), ("extract", "1"), ("extract", "2")]
    assert out["failed"] and out["claims"] == []


def test_single_model_and_default_effort(fake):
    calls, replies = fake
    replies["extract"] = [reply()]
    out = ex.extract_pack(CHUNK, {"7": TEXT}, META, NEWS, tasks=(ex.LARGE,), params={"temperature": 0})
    assert not out["failed"] and out["claims"] == [] and calls[0]["params"] == {"temperature": 0}


def test_redocred_eval_set_is_fixed():
    docs = [{"title": str(i)} for i in range(500)]
    a, b = eval_docs(docs), eval_docs(docs)
    assert a == b and len(a) == 50 and [int(d["title"]) for d in a] == sorted(int(d["title"]) for d in a)
