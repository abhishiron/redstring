"""v0.2.1: embedding batch size option, lone surrogates, per-file isolation (design docs/v0.2.1_design.md).
Fake embeddings (deterministic per text); no network."""
import shutil
import sqlite3
from pathlib import Path

import numpy as np
import pytest

from redstring import cli, ingest, loaders, vector
from redstring.api import Redstring

from test_index import fake_embeddings  # noqa: F401  (autouse fixture)

FIX = Path(__file__).parent / "fixtures" / "loaders"


def _folder(tmp_path, n=4):
    d = tmp_path / "docs"
    d.mkdir(parents=True)
    for i in range(n):
        (d / f"f{i}.md").write_text(f"# Doc {i}\n\n" + " ".join(f"word{i}x{j}" for j in range(400)) + "\n",
                                    encoding="utf-8")
    return d


def _dump(folder):
    db = sqlite3.connect(folder / ".redstring" / "redstring.db")
    docs = db.execute("SELECT id, path, sha256 FROM documents ORDER BY id").fetchall()
    chunks = db.execute("SELECT id, doc_id, ord, text, embedding FROM chunks ORDER BY id").fetchall()
    db.close()
    return docs, chunks


def test_lone_surrogates_become_replacement_characters(tmp_path, monkeypatch):
    bad = "Revenue \ud835 rose \udc00 sharply"
    assert loaders.no_surrogates(bad) == "Revenue \ufffd rose \ufffd sharply"
    monkeypatch.setattr(loaders, "_pdf", lambda p: (f"Page one. {bad}\n", [0], None, None))
    text, *_ = loaders.extract(tmp_path / "x.pdf")
    text.encode("utf-8")  # strict: would raise on a lone surrogate
    d = _folder(tmp_path, 1)
    (d / "x.pdf").write_bytes(b"%PDF-1.4 fake")
    r = Redstring(d).index()
    assert r.added == ["f0.md", "x.pdf"] and r.skipped == []


def test_a_failing_file_is_skipped_with_a_reason_and_the_run_continues(tmp_path, monkeypatch):
    d = _folder(tmp_path, 3)
    real = ingest.read_document

    def read(f, *a, **kw):
        if f.name == "f1.md":
            raise RuntimeError("boom")
        return real(f, *a, **kw)
    monkeypatch.setattr("redstring.api.read_document", read)
    r = Redstring(d).index()
    assert r.added == ["f0.md", "f2.md"] and r.skipped == [("f1.md", "error: RuntimeError: boom")]


def test_previously_indexed_file_that_fails_to_reread_keeps_its_version(tmp_path, monkeypatch):
    d = _folder(tmp_path, 2)
    rs = Redstring(d)
    rs.index()
    before = _dump(d)
    (d / "f1.md").write_text("# Doc 1\n\nchanged text\n", encoding="utf-8")
    real = ingest.read_document

    def read(f, *a, **kw):
        if f.name == "f1.md":
            raise RuntimeError("disk hiccup")
        return real(f, *a, **kw)
    monkeypatch.setattr("redstring.api.read_document", read)
    r = rs.index()
    assert r.removed == [] and r.skipped == [("f1.md", "re-read failed, kept previous version: RuntimeError: disk hiccup")]
    assert _dump(d) == before


def test_embedding_failure_skips_only_that_file_and_others_match_a_clean_run(tmp_path, monkeypatch):
    clean = _folder(tmp_path / "clean", 4)
    (clean / "f2.md").unlink()
    Redstring(clean).index()
    want = _dump(clean)

    bad = _folder(tmp_path / "bad", 4)
    fake = vector.embed_passages

    def embed(texts, batch_size=vector.EMBED_BATCH_SIZE):
        if any("word2x" in t for t in texts):
            raise TypeError("tokenizer: lone surrogate")
        return fake(texts, batch_size)
    monkeypatch.setattr(vector, "embed_passages", embed)
    r = Redstring(bad).index()
    assert r.added == ["f0.md", "f1.md", "f3.md"]
    assert r.skipped == [("f2.md", "error while embedding: TypeError: tokenizer: lone surrogate")]
    assert _dump(bad) == want  # same documents, chunk ids, order and vectors as a run without the bad file


def test_embedding_failure_on_reindex_keeps_previous_version(tmp_path, monkeypatch):
    d = _folder(tmp_path, 2)
    rs = Redstring(d)
    rs.index()
    before = _dump(d)
    (d / "f1.md").write_text("# Doc 1\n\npoison text\n", encoding="utf-8")
    fake = vector.embed_passages

    def embed(texts, batch_size=vector.EMBED_BATCH_SIZE):
        if any("poison" in t for t in texts):
            raise TypeError("bad")
        return fake(texts, batch_size)
    monkeypatch.setattr(vector, "embed_passages", embed)
    r = rs.index()
    assert r.updated == [] and r.skipped == [("f1.md", "re-read failed, kept previous version: error while embedding: "
                                               "TypeError: bad")]
    assert _dump(d) == before


def test_embed_batch_size_reaches_the_embedder_from_api_and_cli(tmp_path, monkeypatch):
    seen = []
    fake = vector.embed_passages
    monkeypatch.setattr(vector, "embed_passages", lambda t, batch_size=vector.EMBED_BATCH_SIZE: seen.append(batch_size)
                        or fake(t, batch_size))
    assert vector.EMBED_BATCH_SIZE == 32
    d = _folder(tmp_path, 1)
    Redstring(d).index()
    (d / "f1.md").write_text("# new\n\ntext\n", encoding="utf-8")
    Redstring(d).index(embed_batch_size=8)
    (d / "f2.md").write_text("# new2\n\ntext\n", encoding="utf-8")
    assert cli.main(["index", str(d), "--quiet", "--embed-batch-size", "4"]) == 0
    assert seen == [32, 8, 4]
    with pytest.raises(SystemExit):
        cli.main(["index", str(d), "--embed-batch-size", "0"])


def test_index_built_by_020_is_unchanged_under_this_version(tmp_path):
    pytest.importorskip("pypdf")
    pytest.importorskip("docx")
    folder = tmp_path / "v020"
    shutil.copytree(FIX / "v020_index", folder)
    r = Redstring(folder).index()
    assert (r.unchanged, r.added, r.updated, r.removed, r.skipped) == (4, [], [], [], [])
    from redstring.extract_folder import _jobs
    docs, skipped = _jobs(Redstring(folder).store(), folder)
    assert skipped == [] and len(docs) == 4
