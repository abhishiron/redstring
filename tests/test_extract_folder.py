"""redstring extract over an indexed folder, with a fake LLM endpoint and fake embeddings: no network."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from redstring import cli, llm, vector
from redstring.api import Redstring

TEXT = ("---\nsource: Wire\ndate: 2024-02-01\n---\n"
        "Sundar Pichai works for Google as chief executive. He spoke at the Mountain View event on Monday.\n")


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(vector, "embed_passages",
                        lambda texts, batch_size=32: np.ones((len(texts), vector.DIM), dtype=np.float32) / vector.DIM**.5)
    for k in ("REDSTRING_PROVIDER", "REDSTRING_MODEL", "REDSTRING_CACHE_ONLY", "REDSTRING_CACHE", "GROQ_API_KEY",
              "OPENROUTER_API_KEY", "REDSTRING_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.setenv("WANDB_PROJECT", "t/p")
    calls = []

    def client(provider):
        def create(model, messages, **kw):
            calls.append(messages)
            item = {"e": [1], "s": {"n": "Sundar Pichai", "t": "person", "a": []}, "r": "works_for",
                    "o": {"n": "Google", "t": "org", "a": []}, "p": [{"k": "role", "v": "chief executive"}], "k": 0.9}
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({"c": [item]})))],
                                   usage=SimpleNamespace(model_dump=lambda: {"prompt_tokens": 1000, "completion_tokens": 900}),
                                   model=model)
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    monkeypatch.setattr(llm, "_client", client)
    (tmp_path / "a.md").write_text(TEXT, encoding="utf-8")
    Redstring(tmp_path).index()
    return tmp_path, calls


def test_estimate_calls_nothing_then_extract_stores_claims_with_file_offsets(folder):
    path, calls = folder
    rs = Redstring(path, provider="wandb")
    est = rs.extract(estimate_only=True)
    assert (est.documents, est.packs) == (1, 1) and est.prompt_tokens > 0 and est.cost_usd > 0 and calls == []
    r = rs.extract()
    assert (r.claims, r.failed_packs, len(calls)) == (1, 0, 1)
    assert r.cost_usd == pytest.approx((1000 * 0.15 + 900 * 0.60) / 1e6, abs=1e-4)
    (c,) = rs.claims()
    text = (path / "a.md").read_bytes().decode("utf-8")  # offsets count the file's own newlines (CRLF on Windows)
    assert (c["subject"], c["relation"], c["object"]) == ("Sundar Pichai", "works_for", "Google")
    assert text[c["evidence_start"]:c["evidence_end"]] == c["evidence"] and c["evidence"].startswith("Sundar Pichai")
    assert c["properties"] == {"role": "chief executive", "role_canonical": "CEO"}
    assert {e["name"] for e in rs.entities()} == {"Sundar Pichai", "Google"}
    assert rs.extract(estimate_only=True).packs == 0  # done; nothing left


def test_changed_file_is_skipped_until_reindexed_and_reindex_drops_old_claims(folder):
    path, calls = folder
    rs = Redstring(path, provider="wandb")
    rs.extract()
    (path / "a.md").write_text(TEXT + "More text about Google and Alphabet in this new line here.\n", encoding="utf-8")
    est = rs.extract(estimate_only=True)
    assert est.packs == 0 and est.skipped == []  # still marked extracted until reindexed
    rs.index()
    assert rs.claims() == []  # replaced document: its claims are gone
    est = rs.extract(estimate_only=True)
    assert est.documents == 1
    (path / "a.md").write_text(TEXT, encoding="utf-8")  # changed again, not reindexed
    est = rs.extract(estimate_only=True)
    assert est.documents == 0 and est.skipped == [("a.md", "changed since indexing; run redstring index")]


def test_cli_extract_needs_yes_when_not_a_terminal(folder, capsys, monkeypatch):
    path, calls = folder
    monkeypatch.chdir(path)
    monkeypatch.setattr("sys.stdin", SimpleNamespace(isatty=lambda: False))
    assert cli.main(["extract", "--provider", "wandb"]) == 1 and calls == []
    assert "1 documents, 1 chunks, 1 calls" in capsys.readouterr().out
    assert cli.main(["extract", "--provider", "wandb", "--yes"]) == 0 and len(calls) == 1
    assert "1 claims kept" in capsys.readouterr().out
    assert cli.main(["inspect", "claims"]) == 0
    assert "Sundar Pichai --works_for--> Google" in capsys.readouterr().out


def test_extract_reads_pdf_and_docx_from_their_extracted_text(folder):
    """P7 (v0.2.1): extract must fingerprint and read PDF/DOCX like index does."""
    pytest.importorskip("pypdf")
    pytest.importorskip("docx")
    import shutil
    from pathlib import Path
    path, calls = folder
    fix = Path(__file__).parent / "fixtures" / "loaders"
    for n in ("pilot_report.pdf", "2026-03-04 pilot review.docx"):
        shutil.copy(fix / n, path / n)
    rs = Redstring(path, provider="wandb")
    assert rs.index().added == ["2026-03-04 pilot review.docx", "pilot_report.pdf"]
    from redstring.extract_folder import _jobs
    docs, skipped = _jobs(rs.store(), path)
    assert skipped == []
    bodies = {d["path"]: d["body"] for d in docs}
    assert "Polling runs every 30 seconds" in bodies["pilot_report.pdf"]
    assert "Predictive ETA is held back." in bodies["2026-03-04 pilot review.docx"]
    est = rs.extract(estimate_only=True)
    assert est.documents == 3 and est.skipped == [] and est.chunks >= 3
