"""v0.5.0 hybrid retrieval (docs/v0.5.0_design.md A, C): the FTS5 keyword index in the store, reciprocal rank fusion,
the v0.5 profile in ask and search, keyword_rank, the schema-2 fallback note, no-FTS5 behaviour, `redstring search`.
Fake embeddings and LLM (test_tools fixtures): no network, no keys."""
import json
import random
import sqlite3
from collections import defaultdict

import pytest

from redstring import cli, store as store_mod, vector
from redstring.api import Redstring
from redstring.ask import KEYWORD_MISSING, NO_FTS5
from redstring.retrieval import fuse
from redstring.tools import Tools
from test_tools import fakes, folder, tools  # noqa: F401  (fixtures; fakes is autouse)


def _check_rrf(v, b):
    """research/bm25_check.py's rule, as run for the Step 0 numbers, plus its tail (the rest of the vector order)."""
    s = defaultdict(float)
    for r in (v, b):
        for k, i in enumerate(r[:200]):
            s[i] += 1 / (60 + k)
    o = sorted(s, key=lambda i: -s[i])
    seen = set(o)
    return o + [i for i in v if i not in seen]


def test_fuse_is_the_checked_rule():
    rng = random.Random(0)
    for _ in range(50):
        v = list(range(500))
        rng.shuffle(v)
        b = rng.sample(range(500), rng.randint(0, 300))
        assert fuse(v, b) == _check_rrf(v, b)
    assert fuse([3, 1, 2], []) == [3, 1, 2]


def _fts_rows(st):
    return dict(st.db.execute("SELECT rowid, body FROM chunks_fts").fetchall())


def test_keyword_index_follows_the_documents(folder):  # noqa: F811
    rs = Redstring(folder)
    st = rs.store()
    assert st.fts and st.db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0] == "3"
    chunks, _ = st.index()
    assert _fts_rows(st) == {c["id"]: vector.embed_text(c) for c in chunks}  # the embedded text, nothing else
    (folder / "zeta.md").write_text("The zebracode rule is in section 4.2.1 of the plan.\n", encoding="utf-8")
    rs.index()
    zeta = [c["id"] for c in st.index()[0] if c["path"] == "zeta.md"]
    assert st.keyword("zebracode") == zeta
    (folder / "zeta.md").write_text("Nothing here any more.\n", encoding="utf-8")
    rs.index()
    assert st.keyword("zebracode") == [] and set(_fts_rows(st)) == {c["id"] for c in st.index()[0]}
    (folder / "zeta.md").unlink()
    rs.index()
    assert set(_fts_rows(st)) == {c["id"] for c in st.index()[0]}
    rs.close()


def test_keyword_query_is_always_quoted_and_codes_match_as_phrases(tmp_path):
    f = tmp_path / "f"
    f.mkdir()
    (f / "a.md").write_text("Backups follow section 4.2.1 strictly.\n", encoding="utf-8")
    (f / "b.md").write_text("Rule 4 has 2 parts and 1 exception; 4 then 2 then 1.\n" * 3, encoding="utf-8")
    rs = Redstring(f)
    rs.index()
    st = rs.store()
    a = [c["id"] for c in st.index()[0] if c["path"] == "a.md"]
    assert st.keyword("what does 4.2.1 say")[0] == a[0]
    for q in ['budget" OR NEAR(x y', "*", "AND", "-backups", "", "  ", "col:umn", "^start", "'", "___"]:
        assert isinstance(st.keyword(q), list)
    rs.close()


def test_v05_search_fuses_and_keeps_cosine_score(folder):  # noqa: F811
    q = "vendor contract item 7"
    v01, v05 = Tools(Redstring(folder, read_only=True), profile="v0.1"), tools(folder)  # tools(): the default
    s = v05.rs.searcher()
    r1, r5 = v01.search(q, k=20), v05.search(q, k=20)
    assert [p.chunk_id for p in r1.passages] == [s.chunks[ci]["id"] for ci in s.by_vec(q)[:20]]
    assert all(p.keyword_rank is None for p in r1.passages) and r1.note is None and r5.note is None
    assert [p.chunk_id for p in r5.passages] == [s.chunks[ci]["id"] for ci in fuse(s.by_vec(q), s.by_kw(q))[:20]]
    assert any(p.keyword_rank for p in r5.passages)
    score = {p.chunk_id: p.score for p in r1.passages + v01.search(q, k=50).passages}
    assert all(score[p.chunk_id] == p.score for p in r5.passages if p.chunk_id in score)  # cosine in every profile


def test_cli_search_json_is_the_tool_result(folder, capsys):  # noqa: F811
    db = str(folder / ".redstring" / "redstring.db")
    for profile in ("v0.1", "v0.5"):
        assert cli.main(["search", "budget review", "--k", "5", "--json", "--profile", profile, "--db", db]) == 0
        got = json.loads(capsys.readouterr().out)
        want = Tools(Redstring(db=db, read_only=True), profile=profile).search("budget review", k=5)
        assert got == json.loads(want.model_dump_json())
    assert cli.main(["search", "budget review", "--db", db]) == 0
    assert "[1] " in capsys.readouterr().out


def _to_schema_2(folder):
    db = sqlite3.connect(folder / ".redstring" / "redstring.db")
    db.execute("DROP TABLE chunks_fts")
    db.execute("UPDATE meta SET value = '2' WHERE key = 'schema_version'")
    db.commit()
    db.close()


def test_schema_2_read_only_falls_back_with_a_note_then_index_upgrades(folder, monkeypatch, fakes):  # noqa: F811
    _to_schema_2(folder)
    t = Tools(Redstring(folder, read_only=True), profile="v0.5")
    r = t.search("budget", k=5)
    s = t.rs.searcher()
    assert r.note == KEYWORD_MISSING
    assert [p.chunk_id for p in r.passages] == [s.chunks[ci]["id"] for ci in s.by_vec("budget")[:5]]
    monkeypatch.setenv("GROQ_API_KEY", "sk-test-tools")
    a = t.rs.ask("Was the budget approved?", profile="v0.5")
    assert a.note == KEYWORD_MISSING and a.settings["retrieval_applied"] == "vector"
    assert t.ask("Was the budget approved?").note == KEYWORD_MISSING
    Redstring(folder).index()  # a writable open upgrades the index
    rs = Redstring(folder, read_only=True)
    assert rs.store().fts
    a = rs.ask("Was the budget approved?", profile="v0.5")
    assert a.note is None and a.settings["retrieval_applied"] == "hybrid"
    assert rs.ask("Was the budget approved?", profile="v0.1").settings["retrieval_applied"] == "vector"


@pytest.mark.parametrize("read_only", [True, False])
def test_old_index_under_the_default_profile(folder, monkeypatch, fakes, read_only):  # noqa: F811
    """A 0.4.x index (schema 2) opened by 0.5.0 with no profile given: read-only, vector ranking with a note;
    writable, upgraded to schema 3 and hybrid ranking. v0.1 is unaffected either way."""
    _to_schema_2(folder)
    monkeypatch.setenv("GROQ_API_KEY", "sk-test-tools")
    rs = Redstring(folder, read_only=read_only)
    t = Tools(rs)
    r, a = t.search("budget", k=5), rs.ask("Was the budget approved?")
    version = rs.store().db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
    if read_only:
        assert version == "2" and not rs.store().fts
        assert r.note == a.note == KEYWORD_MISSING and a.settings["retrieval_applied"] == "vector"
        assert all(p.keyword_rank is None for p in r.passages)
    else:
        assert version == "3" and rs.store().fts
        assert r.note is None and a.note is None and a.settings["retrieval_applied"] == "hybrid"
        assert any(p.keyword_rank for p in r.passages)
    assert a.profile == "v0.5"
    v01 = rs.ask("Was the budget approved?", profile="v0.1")
    assert v01.note is None and v01.settings["retrieval_applied"] == "vector"


def test_without_fts5(tmp_path, monkeypatch, folder):  # noqa: F811
    monkeypatch.setattr(store_mod, "FTS5", False)
    with pytest.raises(RuntimeError, match="no FTS5"):  # a schema-3 index cannot be kept up to date
        Redstring(folder).store()
    f = tmp_path / "plain"
    f.mkdir()
    (f / "a.md").write_text("budget notes\n", encoding="utf-8")
    rs = Redstring(f)
    rs.index()
    assert not rs.store().fts
    assert rs.store().db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0] == "2"
    assert Tools(Redstring(f, read_only=True), profile="v0.1").search("budget").note is None
    r = Tools(Redstring(f, read_only=True)).search("budget")  # the default (hybrid): vector ranking and a note
    assert r.passages and r.note == NO_FTS5
    rs.close()
    monkeypatch.setattr(store_mod, "FTS5", True)
    rs = Redstring(f)
    assert rs.store().fts  # the same index, opened where FTS5 exists, is upgraded
    rs.close()


def test_unknown_retrieval_value_is_an_error(folder, monkeypatch):  # noqa: F811
    monkeypatch.setenv("GROQ_API_KEY", "sk-test-tools")
    with pytest.raises(ValueError, match="retrieval must be one of"):
        Redstring(folder, read_only=True).ask("Was the budget approved?", retrieval="bm25")
