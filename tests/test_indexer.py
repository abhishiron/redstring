"""Background indexing for the MCP server: answers while indexing, sees new files, single writer across processes,
failures keep the server answering, reload only when the change marker moves, symlink guard, index_new_files."""
import os
import subprocess
import sys
import threading

import numpy as np
import pytest

from redstring import api, tools as tools_mod, vector
from redstring.api import IndexLocked, Redstring, write_lock
from redstring.indexer import open_tools
from test_tools import _vec, fakes, folder  # noqa: F401  (fixtures)


@pytest.fixture
def gate(monkeypatch):
    """Embedding blocks until gate.set(): the indexer is caught mid-run."""
    g = threading.Event()

    def slow(texts, batch_size=32):
        assert g.wait(20), "test never opened the gate"
        return np.array([_vec(t) for t in texts], dtype=np.float32)
    monkeypatch.setattr(vector, "embed_passages", slow)
    return g


def note(folder, name, text="budget review vendor contract"):
    (folder / name).write_text(text + "\n", encoding="utf-8")


def test_answers_while_indexing_then_sees_new_files(tmp_path, gate):
    f = tmp_path / "fresh"
    f.mkdir()
    note(f, "a.md")
    t = open_tools(folder=str(f), allow_index=True)
    assert (f / ".redstring" / "redstring.db").exists()  # empty index made before anything is read
    t.indexer.start()
    r = t.search("budget")  # answers from the (empty) index while the indexer waits on the gate
    assert r.passages == [] and r.indexing["state"] in ("scanning", "embedding")
    gate.set()
    assert t.indexer.wait(20)
    r = t.search("budget")
    assert [p.doc_id for p in r.passages] == ["a.md"] and r.indexing is None
    note(f, "b.md")
    run = t.index_new_files()
    assert run.state == "done" and run.added == ["b.md"] and run.unchanged == 1
    assert {p.doc_id for p in t.search("budget").passages} == {"a.md", "b.md"}


def test_indexer_failure_keeps_the_server_answering(folder, monkeypatch, capsys):
    t = open_tools(folder=str(folder))
    monkeypatch.setattr(api, "scan", lambda *a, **kw: (_ for _ in ()).throw(OSError("disk gone")))
    t.indexer.start()
    assert t.indexer.wait(20)
    r = t.search("vendor contract", k=3)
    assert len(r.passages) == 3  # the existing index
    assert r.indexing == {"state": "failed", "reason": "OSError: disk gone"}
    assert t.get_document("note0.md").indexing["state"] == "failed"
    assert "Traceback" in capsys.readouterr().err


def test_other_process_holding_the_lock(folder):
    lock = folder / ".redstring" / "redstring.db.lock"
    holder = subprocess.Popen([sys.executable, "-c", (
        "import sys; from pathlib import Path; from redstring.api import write_lock\n"
        f"with write_lock(Path({str(lock)!r})):\n    print('held', flush=True); sys.stdin.read()")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        with pytest.raises(IndexLocked):
            Redstring(folder).index()  # `redstring index` in a second process refuses too
        t = open_tools(folder=str(folder))
        t.indexer.start()
        assert t.indexer.wait(20)
        r = t.search("vendor contract", k=2)
        assert len(r.passages) == 2 and r.indexing == {"state": "other process"}
    finally:
        holder.stdin.close()
        holder.wait(20)
    assert t.search("vendor contract").indexing is None  # lock free again: state cleared


def test_two_servers_on_one_folder(folder, gate):
    note(folder, "new.md")
    first, second = open_tools(folder=str(folder)), open_tools(folder=str(folder))
    first.indexer.start()
    while (first.indexer.status() or {}).get("state") != "embedding":  # first holds the lock, waiting on the gate
        threading.Event().wait(0.01)
    second.indexer.start()
    assert second.indexer.wait(20)
    assert second.search("budget").indexing == {"state": "other process"}
    gate.set()
    assert first.indexer.wait(20) and first.indexer.report.added == ["new.md"]
    second.request_reload()
    assert "new.md" in {p.doc_id for p in second.search("budget", k=50).passages}
    assert second.search("budget").indexing is None


def test_reload_only_when_the_marker_moves(folder, monkeypatch):
    t = tools_mod.Tools(Redstring(folder, read_only=True))
    t.search("budget")
    loaded = t.rs._searcher
    t.request_reload()
    t.search("budget")
    assert t.rs._searcher is loaded  # marker unchanged: no reload
    note(folder, "later.md")
    Redstring(folder).index()  # another process (or `redstring index`) adds a document
    t.search("budget")
    assert t.rs._searcher is loaded  # checked at most every 30 s
    t._checked -= tools_mod.RELOAD_EVERY
    assert "later.md" in {p.doc_id for p in t.search("budget", k=50).passages}
    assert t.rs._searcher is not loaded


def test_symlink_out_of_the_folder_is_skipped_and_reported(folder, tmp_path):
    outside = tmp_path / "outside.txt"
    target = folder / "sub" / "deep.txt"
    target.unlink()
    try:
        os.symlink(outside, target)
    except OSError:
        pytest.skip("symlinks need privileges here")
    r = Redstring(folder).index()
    assert ("sub/deep.txt", "link points outside the folder") in r.skipped and r.removed == ["sub/deep.txt"]
    assert "sub/deep.txt" not in {d["path"] for d in Redstring(folder).documents()}


def test_index_new_files_waits_reports_later_and_never_runs_twice(folder, gate, monkeypatch):
    monkeypatch.setattr(tools_mod, "INDEX_WAIT", 0.2)
    note(folder, "x.md")
    t = open_tools(folder=str(folder), allow_index=True)
    first = t.index_new_files()
    assert first.state in ("scanning", "embedding")
    thread = t.indexer._thread
    assert t.index_new_files().state in ("scanning", "embedding") and t.indexer._thread is thread  # no second run
    gate.set()
    assert t.indexer.wait(20)
    done = t.index_new_files()  # reports the finished run, starts nothing
    assert done.state == "done" and done.added == ["x.md"] and t.indexer._thread is thread


def test_index_new_files_needs_an_indexer(folder):
    with pytest.raises(tools_mod.ToolError, match="--allow-index"):
        tools_mod.Tools(Redstring(folder, read_only=True)).index_new_files()
    with pytest.raises(ValueError, match="needs --folder"):
        open_tools(db=str(folder / ".redstring" / "redstring.db"), allow_index=True)


def test_write_lock_is_exclusive(tmp_path):
    p = tmp_path / "x.lock"
    with write_lock(p):
        with pytest.raises(IndexLocked):
            with write_lock(p):
                pass
    with write_lock(p):  # released
        pass
