import pytest
from pydantic import ValidationError

from redstring.claims import Claim, Entity, Evidence, text_hash
from redstring.schema import Schema, load_schema

TEXT = "OpenAI chief executive Sam Altman said on Tuesday that the company would release GPT-5."


def ev(start, end, doc_id="d1", text=TEXT):
    return Evidence(doc_id=doc_id, start=start, end=end, sha256=text_hash(text[start:end]), text=text[start:end])


def claim(relation="ceo_of", s=("Sam Altman", "person"), o=("OpenAI", "organisation"), **kw):
    return Claim(subject=Entity(name=s[0], type=s[1]), relation=relation, object=Entity(name=o[0], type=o[1]),
                 evidence=ev(0, 33), confidence=0.9, prompt_version="extract-v1", model="m", **kw)


def test_evidence_checks_offsets_and_hash():
    assert ev(0, 6).text == "OpenAI"
    with pytest.raises(ValidationError, match="sha256"):
        Evidence(doc_id="d1", start=0, end=6, sha256=text_hash("Google"), text="OpenAI")
    with pytest.raises(ValidationError, match="length"):
        Evidence(doc_id="d1", start=0, end=7, sha256=text_hash("OpenAI"), text="OpenAI")
    with pytest.raises(ValidationError, match="after start"):
        Evidence(doc_id="d1", start=5, end=5, sha256=text_hash(""), text="")


def test_claim_fields_and_stable_id():
    c = claim(properties={"role": "CEO"})
    assert c.subject.names() == ["Sam Altman"]
    assert Entity(name="OpenAI", type="organisation", aliases=("Open AI",)).names() == ["OpenAI", "Open AI"]
    assert c.id == claim(properties={"other": 1}).id  # same span + triple
    assert c.id != claim(relation="works_for").id
    with pytest.raises(ValidationError):
        Claim(**{**c.model_dump(), "confidence": 1.5})
    with pytest.raises(ValidationError):
        Entity(name="", type="person")


def test_builtin_schemas_load():
    news = load_schema("news")
    for rel in ["acquired", "invested_in", "sued", "partnered_with", "ceo_of", "works_for", "announced", "released",
                "located_in", "reported", "stated"]:
        assert rel in news.relations
    assert set(news.entity_types) >= {"person", "organisation", "product", "event", "place", "date", "money"}
    rd = load_schema("redocred")
    ids = [r.id for r in rd.relations.values()]
    assert len(ids) == 96 == len(set(ids))
    assert rd.relations["country"].id == "P17"
    assert rd.relations["located_in_the_administrative_territorial_entity"].id == "P131"


def test_schema_check_relation_and_types():
    news = load_schema("news")
    assert news.check(claim()) is None
    assert news.check(claim(relation="likes")) == "unknown_relation:likes"
    assert news.check(claim(s=("OpenAI", "organisation"))) == "type_not_allowed:subject:organisation"
    assert news.check(claim(o=("OpenAI", "company"))) == "unknown_type:object:company"
    assert load_schema("redocred").check(claim(relation="country", s=("x", "place"), o=("y", "place"))) is None


def test_schema_rejects_undeclared_types_and_loads_paths(tmp_path):
    with pytest.raises(ValidationError, match="undeclared"):
        Schema(name="x", entity_types={"person": ""}, relations={"r": {"description": "", "object": ["robot"]}})
    p = tmp_path / "mine.yaml"
    p.write_text("name: mine\nentity_types: {person: a person}\nrelations: {knows: {description: d}}\n")
    assert load_schema(p).relations["knows"].subject == []
