import json
import sqlite3

import numpy as np
import pytest

from redstring import cli, vector
from redstring.api import Redstring
from redstring.ingest import read_document, resolve_metadata, split_front_matter
from redstring.store import Store


@pytest.fixture(autouse=True)
def fake_embeddings(monkeypatch):
    """Deterministic unit vectors from the text hash: no model download in unit tests."""
    def embed(texts, batch_size=32):
        out = np.array([np.random.default_rng(abs(hash(t)) % 2**32).standard_normal(vector.DIM) for t in texts],
                       dtype=np.float32).reshape(len(texts), vector.DIM)
        return out / np.linalg.norm(out, axis=1, keepdims=True) if len(texts) else out
    monkeypatch.setattr(vector, "embed_passages", embed)


def write(folder, rel, text):
    p = folder / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        p.write_bytes(text)
    else:
        p.write_bytes(text.encode("utf-8"))
    return p


def test_front_matter_dates_become_iso_and_bad_yaml_stays_text():
    fm, off, warn = split_front_matter("---\ntitle: Memo\ndate: 2024-03-01\n---\nBody")
    assert fm["title"] == "Memo" and off == len("---\ntitle: Memo\ndate: 2024-03-01\n---\n") and warn is None
    meta, origin, _ = resolve_metadata("a.md", "Body", fm, None)
    assert meta == {"title": "Memo", "source": None, "date": "2024-03-01"}
    assert origin == {"title": "front_matter", "source": "none", "date": "front_matter"}
    fm, off, warn = split_front_matter("---\ntitle: [unclosed\n---\nBody")
    assert fm == {} and off == 0 and "not parsed" in warn
    fm, off, _ = split_front_matter("---\r\nsource: Wiki\r\n---\r\nBody")
    assert fm == {"source": "Wiki"} and off == len("---\r\nsource: Wiki\r\n---\r\n")


def test_metadata_precedence_sidecar_front_matter_filename_heading():
    meta, origin, warns = resolve_metadata(
        "notes/2024-05-06 standup.md", "# Standup notes\ntext", {"title": "FM title", "published": "bad date"},
        {"path": "x", "source": "Team wiki"})
    assert meta == {"title": "FM title", "source": "Team wiki", "date": "2024-05-06"}
    assert origin == {"title": "front_matter", "source": "sidecar", "date": "filename"}
    assert warns == ["front_matter date 'bad date' is not an ISO date, ignored"]
    meta, origin, _ = resolve_metadata("plain.txt", "# not a heading in txt", {}, None)
    assert meta == {"title": "plain", "source": None, "date": None}  # no mtime, no heading in .txt
    meta, origin, _ = resolve_metadata("n.md", "intro\n# Real Title ##\n", {}, None)
    assert meta["title"] == "Real Title" and origin["title"] == "heading"
    meta, _, _ = resolve_metadata("report_20231107.txt", "", {}, None)
    assert meta["date"] == "2023-11-07"


def test_chunk_lines_point_into_the_file_including_front_matter(tmp_path):
    words = [f"w{i}" for i in range(150)]
    body = "\n".join(" ".join(words[i:i + 10]) for i in range(0, 150, 10))  # 15 lines of 10 words
    f = write(tmp_path, "a.md", "---\ntitle: T\n---\n" + body)
    doc = read_document(f, tmp_path, {})
    text = f.read_text(encoding="utf-8")
    assert doc["body_line"] == 4 and len(doc["chunks"]) == 2
    c0, c1 = doc["chunks"]
    assert (c0["line_start"], c0["line_end"]) == (4, 13) and (c1["line_start"], c1["line_end"]) == (12, 18)
    for c in doc["chunks"]:
        assert text[c["char_start"]:c["char_end"]].split() == c["text"].split()


def test_index_is_incremental_and_skips_hidden_and_non_utf8(tmp_path):
    docs = tmp_path / "docs"
    write(docs, "a.md", "---\nsource: Wiki\n---\nalpha beta gamma")
    write(docs, "sub/b.txt", "delta epsilon")
    write(docs, ".hidden/c.md", "secret")
    write(docs, "latin1.txt", "caf\xe9".encode("latin-1"))
    write(docs, "broken.pdf", "x")  # listed as skipped (unreadable, or the [pdf] extra missing), never indexed
    write(docs, "other.xlsx", "x")  # not a supported type: not even listed
    rs = Redstring(docs)
    r = rs.index()
    assert r.added == ["a.md", "sub/b.txt"] and r.chunks == 2
    assert [s[0] for s in r.skipped] == ["broken.pdf", "latin1.txt"] and r.skipped[1][1] == "not UTF-8"
    assert r.skipped[0][1].startswith(("not a readable PDF", "install redstring-kg[pdf]"))
    assert (docs / ".redstring" / ".gitignore").read_text() == "*\n"
    assert rs.index().unchanged == 2  # nothing to do
    write(docs, "sub/b.txt", "delta epsilon zeta")
    (docs / "a.md").unlink()
    write(docs, "metadata.jsonl", json.dumps({"path": "sub/b.txt", "source": "Mail"}) + "\n")
    r = rs.index()
    assert r.updated == ["sub/b.txt"] and r.removed == ["a.md"] and r.chunks == 1
    (d,) = rs.documents()
    assert (d["path"], d["source"], d["chunks"]) == ("sub/b.txt", "Mail", 1)
    chunks, vecs = rs.store().index()
    assert vecs.shape == (1, vector.DIM) and chunks[0]["text"] == "delta epsilon zeta"
    assert rs.stats()["metadata"]["source"] == {"sidecar": 1}


def test_sidecar_change_alone_reindexes_the_document(tmp_path):
    write(tmp_path, "a.txt", "one two")
    rs = Redstring(tmp_path)
    rs.index()
    write(tmp_path, "metadata.jsonl", '{"path": "a.txt", "date": "2023-01-02"}\n')
    assert rs.index().updated == ["a.txt"]
    assert rs.documents()[0]["date"] == "2023-01-02"


def test_bad_sidecar_line_is_an_error(tmp_path):
    write(tmp_path, "metadata.jsonl", "{not json}\n")
    with pytest.raises(ValueError, match="line 1"):
        Redstring(tmp_path).index()


def test_store_refuses_other_settings(tmp_path):
    db = tmp_path / "x.db"
    Store(db, create=True).close()
    con = sqlite3.connect(db)
    con.execute("UPDATE meta SET value = 'other-model' WHERE key = 'embedding_model'")
    con.commit()
    con.close()
    with pytest.raises(RuntimeError, match="other settings"):
        Store(db)


def test_custom_db_location_gets_no_gitignore(tmp_path):
    write(tmp_path / "d", "a.txt", "x y")
    Redstring(tmp_path / "d", db=tmp_path / "elsewhere.db").index()
    assert not (tmp_path / ".gitignore").exists() and (tmp_path / "elsewhere.db").exists()


def test_missing_folder_clear_error_and_nothing_written(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["index", "no_such_folder"]) == 1
    err = capsys.readouterr().err
    assert err.strip() == f"error: Folder not found: {(tmp_path / 'no_such_folder').resolve()}"
    with pytest.raises(NotADirectoryError, match="Folder not found: "):
        Redstring(tmp_path / "also_missing").index()
    assert list(tmp_path.iterdir()) == []  # no folder, index or lock file created


def test_cli_index_and_inspect(tmp_path, capsys, monkeypatch):
    write(tmp_path / "notes", "2024-01-02-a.md", "# Title A\nsome words here")
    assert cli.main(["index", str(tmp_path / "notes"), "--quiet"]) == 0
    assert "1 added" in capsys.readouterr().out
    monkeypatch.chdir(tmp_path / "notes")
    assert cli.main(["inspect"]) == 0
    out = capsys.readouterr().out
    assert "documents  1" in out and "date       1 of 1 (filename 1)" in out
    assert cli.main(["inspect", "chunks", "2024-01-02-a.md"]) == 0
    assert "lines 1-2" in capsys.readouterr().out
    monkeypatch.chdir(tmp_path)
    assert cli.main(["inspect"]) == 1  # no index here or above
