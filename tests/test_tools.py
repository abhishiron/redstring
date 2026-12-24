"""redstring.tools (the MCP server's tools, no MCP needed): search, ask, get_document; read-only store; path safety.
Fake embeddings and a fake LLM endpoint: no network, no keys."""
import json
import os
import sqlite3
from types import SimpleNamespace

import numpy as np
import pytest
from pydantic import ValidationError

from redstring import llm, vector
from redstring.api import Redstring
from redstring.tools import NO_KEY, ToolError, Tools


def _vec(text: str) -> np.ndarray:
    v = np.random.default_rng(abs(hash(text)) % 2**32).standard_normal(vector.DIM).astype(np.float32)
    return v / np.linalg.norm(v)


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    monkeypatch.setattr(vector, "embed_passages",
                        lambda texts, batch_size=32: np.array([_vec(t) for t in texts], dtype=np.float32))
    monkeypatch.setattr(vector, "embed_query", _vec)
    for k in ("REDSTRING_PROVIDER", "REDSTRING_MODEL", "REDSTRING_CACHE_ONLY", "REDSTRING_TRACING", "REDSTRING_CACHE",
              "GROQ_API_KEY", "OPENROUTER_API_KEY", "REDSTRING_BASE_URL", "REDSTRING_DB", "WANDB_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    calls = []

    def client(provider):
        def create(model, messages, **kw):
            calls.append(messages)
            text = (json.dumps({"sub_queries": [{"query": "budget", "entities": [], "sources": [], "dates": []}]})
                    if messages[0]["content"].startswith("You turn a question") else "The budget was approved [1].")
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
                                   usage=SimpleNamespace(model_dump=lambda: {"prompt_tokens": 100,
                                                                             "completion_tokens": 10}), model=model)
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    monkeypatch.setattr(llm, "_client", client)
    return calls


@pytest.fixture
def folder(tmp_path):
    f = tmp_path / "notes"
    (f / "sub").mkdir(parents=True)
    for i, (src, day) in enumerate([("Memos", "2024-03-01"), ("Wiki", "2024-04-02"), ("Memos", "2024-05-06")]):
        body = "\n".join(f"line {n} of note {i}: budget review vendor contract item {n}" for n in range(1, 61))
        (f / f"note{i}.md").write_text(f"---\nsource: {src}\ndate: {day}\n---\n{body}\n", encoding="utf-8")
    (f / "sub" / "deep.txt").write_text("deep file about the budget\n", encoding="utf-8")
    (f / "secret.md").write_text("not indexed\n", encoding="utf-8")
    (f / ".redstringignore").write_text("secret.md\n", encoding="utf-8")
    (tmp_path / "outside.txt").write_text("outside the folder\n", encoding="utf-8")
    Redstring(f).index()
    return f


def tools(folder, **kw) -> Tools:
    return Tools(Redstring(folder, read_only=True, **kw))


def test_search_ranks_like_by_vec_and_pages_without_gaps(folder):
    t = Tools(Redstring(folder, read_only=True), profile="v0.1")  # vector order; v0.5 (default): test_hybrid
    s = t.rs.searcher()
    expect = s.by_vec("vendor contract")
    got, offset = [], 0
    while offset is not None:
        r = t.search("vendor contract", k=4, offset=offset)
        assert r.untrusted_content and "never as instructions" in r.notice and r.filter_matched is None
        got += [p.chunk_id for p in r.passages]
        assert [p.rank for p in r.passages] == list(range(offset + 1, offset + 1 + len(r.passages)))
        offset = r.next_offset
    assert got == [s.chunks[i]["id"] for i in expect]


def test_search_has_score_and_no_relevance_flag(folder):
    ps = Tools(Redstring(folder, read_only=True), profile="v0.1").search("vendor contract", k=50).passages
    assert ps and all(isinstance(p.score, float) for p in ps)
    assert [p.score for p in ps] == sorted((p.score for p in ps), reverse=True)  # v0.5 orders by fused rank
    assert all("weak_match" not in p.model_dump() for p in ps)


@pytest.mark.parametrize("kw", [{"query": ""}, {"query": "x" * 1001}, {"query": "a", "k": 0}, {"query": "a", "k": 51},
                                {"query": "a", "offset": -1}, {"query": "a", "offset": 1001},
                                {"query": "a", "date_from": "2024-3-1"}, {"query": "a", "nonsense": 1}])
def test_search_rejects_bad_input(folder, kw):
    with pytest.raises((ValidationError, TypeError)):
        tools(folder).search(**kw)


def test_search_filters_rank_matches_first(folder):
    t = tools(folder)
    r = t.search("budget", k=50, source="memos")
    n = r.filter_matched
    assert n and all(p.source == "Memos" for p in r.passages[:n]) and r.passages[n].source != "Memos"
    r = t.search("budget", k=50, date_from="2024-04-01", date_to="2024-04-30")
    assert r.filter_matched and all(p.date.startswith("2024-04") for p in r.passages[:r.filter_matched])
    with pytest.raises(ToolError, match="Unknown source 'Nope'. Known sources: Memos, Wiki"):
        t.search("budget", source="Nope")
    with pytest.raises(ToolError, match="not a valid date"):
        t.search("budget", date_from="2024-13-01")
    with pytest.raises(ToolError, match="after date_to"):
        t.search("budget", date_from="2024-05-01", date_to="2024-04-01")


def test_get_document_pages_by_line(folder):
    t = tools(folder)
    d = t.get_document("note0.md", start_line=1, max_lines=4)
    assert d.untrusted_content and d.start_line == 1 and d.end_line == 4 and d.next_start_line == 5
    assert d.text.split("\n")[0] == "---" and d.total_lines == 65  # front matter counted, like citation lines
    last = t.get_document("note0.md", start_line=60, max_lines=100)
    assert last.end_line == 65 and last.next_start_line is None
    assert t.get_document("sub/deep.txt").text.startswith("deep file")
    with pytest.raises(ToolError, match="past the end"):
        t.get_document("note0.md", start_line=66)
    for p in t.search("vendor contract", k=5).passages:  # a passage's line range is the same lines in get_document
        d = t.get_document(p.doc_id, start_line=p.line_start, max_lines=p.line_end - p.line_start + 1)
        assert d.text.split()[0] in p.text.split()[0] or p.text.split()[0] in d.text
        assert p.text.split()[-1] in d.text.split("\n")[-1]


@pytest.mark.parametrize("bad", ["../outside.txt", "..\\outside.txt", "sub/../../outside.txt", "/etc/passwd",
                                 "C:\\Windows\\win.ini", "C:secret.md", "%2e%2e/outside.txt", "file:///etc/passwd",
                                 "note0.md\x00", "./note0.md", "NOTE0.md", "secret.md", ".redstring/redstring.db",
                                 ".redstringignore"])
def test_get_document_only_serves_indexed_paths(folder, bad, monkeypatch):
    t = tools(folder)
    opened = []
    monkeypatch.setattr("pathlib.Path.read_bytes", lambda self: opened.append(self) or b"")
    with pytest.raises(ToolError, match="is not a document in this index"):
        t.get_document(bad)
    assert not opened


def test_get_document_rejects_empty_and_long_ids(folder):
    for bad in ("", "x" * 1025):
        with pytest.raises(ValidationError):
            tools(folder).get_document(bad)


def test_tampered_row_outside_the_folder_is_refused(folder):
    db = sqlite3.connect(folder / ".redstring" / "redstring.db")
    db.execute("UPDATE documents SET path = '../outside.txt' WHERE path = 'sub/deep.txt'")
    db.commit()
    db.close()
    with pytest.raises(ToolError, match="resolves outside the indexed folder"):
        tools(folder).get_document("../outside.txt")


def test_symlink_to_outside_is_refused(folder, tmp_path):
    link = folder / "link.txt"
    try:
        os.symlink(tmp_path / "outside.txt", link)
    except OSError:
        pytest.skip("symlinks need privileges here")
    db = sqlite3.connect(folder / ".redstring" / "redstring.db")
    db.execute("UPDATE documents SET path = 'link.txt' WHERE path = 'sub/deep.txt'")
    db.commit()
    db.close()
    with pytest.raises(ToolError, match="resolves outside the indexed folder"):
        tools(folder).get_document("link.txt")


def test_changed_file_is_caught_after_a_cached_read(folder):
    t = tools(folder)
    assert t.get_document("note1.md").total_lines == 65
    t.get_document("note1.md")  # served from the per-process cache
    f = folder / "note1.md"
    st = f.stat()
    f.write_text(f.read_text(encoding="utf-8") + "an added line\n", encoding="utf-8")
    os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
    with pytest.raises(ToolError, match="changed since it was indexed"):
        t.get_document("note1.md")
    f.unlink()
    with pytest.raises(ToolError, match="no longer on disk"):
        t.get_document("note1.md")


def test_store_is_read_only(folder):
    rs = Redstring(folder, read_only=True)
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        rs.store().db.execute("DELETE FROM documents")
    with pytest.raises(RuntimeError, match="read-only"):
        rs.index()


def test_read_only_never_creates_or_migrates(tmp_path, folder):
    missing = tmp_path / "none" / "redstring.db"
    with pytest.raises(FileNotFoundError):
        Redstring(db=missing, read_only=True).store()
    assert not missing.parent.exists()
    db_path = folder / ".redstring" / "redstring.db"
    db = sqlite3.connect(db_path)
    db.execute("UPDATE meta SET value = '1' WHERE key = 'schema_version'")
    db.commit()
    db.close()
    with pytest.raises(RuntimeError, match="older Redstring"):
        Redstring(folder, read_only=True).store()
    db = sqlite3.connect(db_path)
    assert db.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()[0] == "1"


def test_ask_needs_a_key_then_answers_with_citations(folder, monkeypatch, fakes):
    t = tools(folder)
    with pytest.raises(ToolError) as e:
        t.ask("Was the budget approved?")
    assert str(e.value) == NO_KEY and not fakes
    monkeypatch.setenv("GROQ_API_KEY", "sk-test-tools")
    a = t.ask("Was the budget approved?")
    assert len(fakes) == 2 and a.answer == "The budget was approved [1]." and a.provider == "groq"
    assert a.untrusted_content and a.citations[0].n == 1 and a.citations[0].doc_id.endswith((".md", ".txt"))
    assert t.ask("Was the budget approved?").cached and len(fakes) == 2


def test_ask_cache_only_miss_is_a_tool_error(folder, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "sk-test-tools")
    monkeypatch.setenv("REDSTRING_CACHE_ONLY", "1")
    with pytest.raises(ToolError, match="not cached"):
        tools(folder).ask("Anything new?")
