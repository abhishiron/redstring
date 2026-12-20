"""Graph tools (resolve_entity, facts_about, path_between) on a small index whose claims are stored through
extract_folder.insert_claim, the code path extract and the Phase 6 import use. Fake embeddings: no network."""
import sqlite3

import pytest
from pydantic import ValidationError

from redstring import tools as t
from redstring.api import Redstring
from redstring.claims import Claim, text_hash
from redstring.extract_folder import insert_claim
from redstring.store import Store
from redstring.tools import NO_CLAIMS, ToolError, Tools
from test_tools import fakes, folder  # noqa: F401  (fixtures)

DOCS = {  # path: (date, body); evidence sentences sit on later lines so line numbers are > 1
    "a.md": ("2024-01-10", "Intro line.\nAcme acquired Beta last year.\nCarol Smith leads Beta.\n"),
    "b.md": ("2024-03-05", "Other news.\n\nAcme acquired Beta in a big deal.\n"),
    "c.md": ("2024-02-01", "Beta partnered with Delta Corp.\nDelta Corp plans to buy Omega.\n"),
    "d.md": ("2023-12-01", "Acme was founded in 2023.\nOmega was founded in 2023.\n"),
}
E = {"Acme": "org", "Beta": "org", "Carol Smith": "person", "Delta Corp": "org", "Omega": "org", "2023": "date"}
CLAIMS = [  # (path, subject, relation, object, evidence, status, grounding distance)
    ("a.md", "Acme", "acquired", "Beta", "Acme acquired Beta last year.", "asserted", "same_sentence"),
    ("b.md", "Acme", "acquired", "Beta", "Acme acquired Beta in a big deal.", "asserted", "same_sentence"),
    ("a.md", "Carol Smith", "ceo_of", "Beta", "Carol Smith leads Beta.", "asserted", "same_sentence"),
    ("c.md", "Beta", "partnered_with", "Delta Corp", "Beta partnered with Delta Corp.", "asserted", "adjacent"),
    ("c.md", "Delta Corp", "acquired", "Omega", "Delta Corp plans to buy Omega.", "planned", "same_sentence"),
    ("d.md", "Acme", "founded_in", "2023", "Acme was founded in 2023.", "asserted", "same_sentence"),
    ("d.md", "Omega", "founded_in", "2023", "Omega was founded in 2023.", "asserted", "same_sentence"),
]


def _claim(body: str, s, rel, o, ev, status, gd) -> Claim:
    start = body.index(ev)
    return Claim(subject={"name": s, "type": E[s]}, relation=rel, object={"name": o, "type": E[o]}, status=status,
                 evidence={"doc_id": "x", "start": start, "end": start + len(ev), "sha256": text_hash(ev), "text": ev},
                 confidence=0.9, grounding_distance=gd, prompt_version="test", model="test")


@pytest.fixture
def graph(tmp_path):
    f = tmp_path / "kg"
    f.mkdir()
    for p, (day, body) in DOCS.items():
        (f / p).write_text(f"---\nsource: Wire\ndate: {day}\n---\n{body}", encoding="utf-8", newline="")
    (f / "e.md").write_text("A document that was not extracted.\n", encoding="utf-8")
    Redstring(f).index()
    store = Store(f / ".redstring" / "redstring.db")
    docs = {r["path"]: dict(r) for r in store.db.execute("SELECT id, path, body_offset FROM documents")}
    with store.db:
        for p, *c in CLAIMS:
            insert_claim(store, docs[p], _claim(DOCS[p][1], *c))
        store.db.executemany("UPDATE documents SET extracted_at = 'x' WHERE path = ?", [(p,) for p in DOCS])
    store.close()
    return f


def tl(f) -> Tools:
    return Tools(Redstring(f, read_only=True))


def eid(tools, name) -> int:
    return next(e.entity_id for e in tools.resolve_entity(name).entities if e.name == name)


def test_resolve_entity_ranks_exact_then_tokens_then_fuzzy(graph):
    tools = tl(graph)
    r = tools.resolve_entity("Beta")
    assert [(e.name, e.match) for e in r.entities][:1] == [("Beta", "exact")]
    assert r.entities[0].claims == 4 and r.entities[0].documents == 3 and r.entities[0].type == "org"
    assert r.untrusted_content is True and r.coverage == {"extracted_documents": 4, "documents": 5}
    assert [(e.name, e.match) for e in tools.resolve_entity("smith").entities] == [("Carol Smith", "tokens")]
    assert [(e.name, e.match) for e in tools.resolve_entity("Delta").entities] == [("Delta Corp", "tokens")]
    assert [(e.name, e.match) for e in tools.resolve_entity("Acmee").entities] == [("Acme", "fuzzy")]
    assert tools.resolve_entity("Zzyzx").entities == []
    assert tools.resolve_entity("Smi").entities == []  # tokens match whole words only
    assert len(tools.resolve_entity("Corp Delta", limit=1).entities) == 1
    with pytest.raises(ToolError, match="no words"):
        tools.resolve_entity("!!!")


def test_facts_about_ranks_by_confidence_and_shows_every_status(graph):
    tools = tl(graph)
    beta = eid(tools, "Beta")
    r = tools.facts_about(beta)
    got = [(f.subject.name, f.relation, f.object.name, f.confidence.level, f.confidence.supporting_documents)
           for f in r.facts]
    assert got == [("Acme", "acquired", "Beta", "high", 2), ("Acme", "acquired", "Beta", "high", 2),
                   ("Carol Smith", "ceo_of", "Beta", "medium", 1), ("Beta", "partnered_with", "Delta Corp", "low", 1)]
    assert [f.document_date[:10] for f in r.facts[:2]] == ["2024-03-05", "2024-01-10"]  # newest first among ties
    assert r.total == 4 and r.next_offset is None and "not a probability" in r.confidence_note
    statuses = [f.status for f in tools.facts_about(eid(tools, "Omega")).facts]
    assert sorted(statuses) == ["asserted", "planned"]


def test_facts_about_pages_without_gaps_and_filters_by_relation(graph):
    tools = tl(graph)
    beta = eid(tools, "Beta")
    every = [f.claim_id for f in tools.facts_about(beta).facts]
    seen, offset = [], 0
    while offset is not None:
        r = tools.facts_about(beta, limit=1, offset=offset)
        seen += [f.claim_id for f in r.facts]
        offset = r.next_offset
    assert seen == every
    only = tools.facts_about(beta, relation="acquired")
    assert {f.relation for f in only.facts} == {"acquired"} and only.total == 2
    with pytest.raises(ToolError, match="Unknown relation 'bought'.*acquired, ceo_of, founded_in, partnered_with"):
        tools.facts_about(beta, relation="bought")


def test_evidence_lines_equal_get_document_lines(graph):
    tools = tl(graph)
    for f in tools.facts_about(eid(tools, "Beta")).facts + tools.facts_about(eid(tools, "Omega")).facts:
        ev = f.evidence
        assert ev.line_start > 1
        doc = tools.get_document(ev.doc_id, start_line=ev.line_start, max_lines=ev.line_end - ev.line_start + 1)
        assert ev.text in doc.text
        raw = (graph / ev.doc_id).read_text(encoding="utf-8")
        assert raw[ev.char_start:ev.char_end] == ev.text  # file offsets


def test_evidence_lines_are_null_when_the_file_changed(graph):
    tools = tl(graph)
    (graph / "c.md").write_text("changed\n", encoding="utf-8")
    f = next(x for x in tools.facts_about(eid(tools, "Delta Corp")).facts if x.evidence.doc_id == "c.md")
    assert (f.evidence.line_start, f.evidence.line_end) == (None, None) and f.evidence.text


def test_path_between_found_not_found_and_no_date_bridges(graph):
    tools = tl(graph)
    acme, delta, omega, beta = (eid(tools, n) for n in ("Acme", "Delta Corp", "Omega", "Beta"))
    r = tools.path_between(acme, delta)
    assert r.found and not r.truncated
    hops = r.paths[0]
    assert [(h.from_entity.name, h.relation, h.direction, h.to_entity.name) for h in hops] == [
        ("Acme", "acquired", "forward", "Beta"), ("Beta", "partnered_with", "forward", "Delta Corp")]
    assert hops[0].confidence.level == "high" and hops[0].evidence.line_start
    rev = tools.path_between(beta, acme, max_hops=1).paths[0][0]
    assert (rev.from_entity.name, rev.direction, rev.to_entity.name) == ("Beta", "reverse", "Acme")
    # Acme-2023-Omega goes through a date; Delta-Omega is only planned: neither counts
    none = tools.path_between(acme, omega)
    assert not none.found and none.paths == [] and none.message == "no path within 3 hops"
    assert not tools.path_between(acme, delta, max_hops=1).found
    date = eid(tools, "2023")
    assert tools.path_between(acme, date, max_hops=1).found  # a date may be an endpoint


def test_path_between_truncates_at_the_edge_cap(graph, monkeypatch):
    monkeypatch.setattr(t, "EDGE_CAP", 2)
    tools = tl(graph)
    r = tools.path_between(eid(tools, "Carol Smith"), eid(tools, "Delta Corp"))
    assert r.truncated and not r.found and "stopped at 2 edges" in r.message


def test_unknown_ids_and_same_ids_point_to_resolve_entity(graph):
    tools = tl(graph)
    with pytest.raises(ToolError, match="entity_id 999 is not an entity.*resolve_entity"):
        tools.facts_about(999)
    with pytest.raises(ToolError, match="b_id 999 is not an entity.*resolve_entity"):
        tools.path_between(1, 999)
    with pytest.raises(ToolError, match="same entity.*resolve_entity"):
        tools.path_between(1, 1)
    for bad in ({"max_hops": 4}, {"limit": 0}):
        with pytest.raises(ValidationError):
            tools.path_between(1, 2, **bad)
    with pytest.raises(ValidationError):
        tools.facts_about(0)
    with pytest.raises(ValidationError):
        tools.resolve_entity("x" * 201)


def test_graph_tools_on_an_index_without_claims(folder):
    tools = Tools(Redstring(folder, read_only=True))
    assert not tools.has_claims()
    for call in (lambda: tools.resolve_entity("budget"), lambda: tools.facts_about(1),
                 lambda: tools.path_between(1, 2)):
        with pytest.raises(ToolError) as e:
            call()
        assert str(e.value) == NO_CLAIMS


def test_graph_tools_stay_read_only(graph):
    tools = tl(graph)
    db = graph / ".redstring" / "redstring.db"
    before = db.read_bytes()
    tools.resolve_entity("Beta")
    tools.facts_about(eid(tools, "Beta"))
    tools.path_between(eid(tools, "Acme"), eid(tools, "Delta Corp"))
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        tools.rs.store().db.execute("DELETE FROM claims")
    assert db.read_bytes() == before
