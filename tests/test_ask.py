"""The ask pipeline with fake embeddings and a fake LLM endpoint: no network, no keys."""
import json
import random
from types import SimpleNamespace

import numpy as np
import pytest

from redstring import llm, vector
from redstring.api import Redstring
from redstring.ask import cited_numbers, normalize_citations

KEY = "sk-LEAKCHECK-ask-91c2"
DECOMP = {"sub_queries": [
    {"query": "TechCrunch report on the chip deal", "entities": [], "sources": ["TechCrunch"],
     "dates": [{"text": "October 3, 2023", "value": "2023-10-03", "kind": "publish"}]},
    {"query": "The Verge coverage of the chip deal", "entities": [], "sources": ["The Verge"], "dates": []}]}


def _vec(text: str) -> np.ndarray:
    v = np.random.default_rng(abs(hash(text)) % 2**32).standard_normal(vector.DIM).astype(np.float32)
    return v / np.linalg.norm(v)


@pytest.fixture(autouse=True)
def fakes(monkeypatch, tmp_path):
    monkeypatch.setattr(vector, "embed_passages",
                        lambda texts, batch_size=32: np.array([_vec(t) for t in texts], dtype=np.float32))
    monkeypatch.setattr(vector, "embed_query", _vec)
    monkeypatch.setattr(vector, "embedder", lambda: None)
    for k in ("REDSTRING_PROVIDER", "REDSTRING_MODEL", "REDSTRING_CACHE_ONLY", "REDSTRING_TRACING", "REDSTRING_CACHE",
              "GROQ_API_KEY", "OPENROUTER_API_KEY", "REDSTRING_BASE_URL", "REDSTRING_DB"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("WANDB_API_KEY", KEY)
    monkeypatch.setenv("WANDB_PROJECT", "team/test")
    calls = []

    def client(provider):
        def create(model, messages, **kw):
            calls.append({"provider": provider, "model": model, "messages": messages, "kw": kw})
            system = messages[0]["content"]
            text = (json.dumps(calls.reply_decomp) if system.startswith("You turn a question")
                    else calls.reply_answer)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
                                   usage=SimpleNamespace(model_dump=lambda: {"prompt_tokens": 100, "completion_tokens": 10}),
                                   model=model)
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    calls = type("Calls", (list,), {})()
    calls.reply_decomp, calls.reply_answer = DECOMP, "Yes"
    monkeypatch.setattr(llm, "_client", client)
    return calls


def corpus() -> list[dict]:
    rng = random.Random(0)
    vocab = "chip deal market price launch phone court ruling team season data model court vote".split()
    meta = [("TechCrunch", "2023-10-03T14:00:00+00:00"), ("The Verge", "2023-10-05T09:30:00+00:00"),
            ("TechCrunch", "2023-11-20T08:00:00+00:00"), ("Wired", "2023-12-01T12:00:00+00:00")]
    return [{"title": f"Story {i}: the {rng.choice(vocab)} news", "source": s, "published_at": p,
             "body": "\n".join(" ".join(rng.choice(vocab) for _ in range(12)) for _ in range(20))}
            for i, (s, p) in enumerate(meta)]


def test_label_mode_sends_the_phase3_calls_byte_for_byte(tmp_path, monkeypatch, fakes):
    from research import vector_index
    from research.entity_retrieval import make_retriever
    from research.evaluate import HYBRID_K, answer
    from research.phase4_repro import export_markdown

    monkeypatch.setattr(vector_index, "INDEX_DIR", tmp_path / "npy")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    docs = corpus()
    q = "Did the TechCrunch report published on October 3, 2023 and The Verge report agree on the chip deal?"
    ref = answer("decomp2", q, "wandb", make_retriever("decomp2", docs, vector_index.VectorIndex(docs), "wandb"),
                 k=HYBRID_K)
    assert len(fakes) == 2 and ref["text"] == "Yes"

    export_markdown(docs, tmp_path / "md")
    monkeypatch.setenv("REDSTRING_CACHE", str(tmp_path / "cache"))  # the research run's cache
    rs = Redstring(tmp_path / "md")
    rs.index()
    got = rs.ask(q, style="label", provider="wandb", decompose_prompt="v2", profile="v0.1")
    assert len(fakes) == 2, "package calls differ from the Phase 3 calls (cache miss)"
    assert got.cached and got.text == "Yes" and got.model == "openai/gpt-oss-120b"
    assert [int(c.path.split(".")[0]) for c in got.citations] == ref["context_docs"]


def test_answer_style_maps_citations_to_lines_and_flags_invalid_numbers(tmp_path, fakes):
    (tmp_path / "a.md").write_text("---\nsource: TechCrunch\ndate: 2023-10-03\n---\n" + "chip deal news\n" * 5,
                                   encoding="utf-8")
    (tmp_path / "b.txt").write_text("unrelated words about phones", encoding="utf-8")
    rs = Redstring(tmp_path)
    rs.index()
    fakes.reply_answer = "The deal was agreed [1]. Phones are unrelated [2, 9]."
    a = rs.ask("What about the chip deal?")
    assert [c.n for c in a.citations] == [1, 2] and a.invalid_citations == [9]
    c = next(c for c in a.citations if c.path == "a.md")
    assert (c.line_start, c.line_end, c.source, c.date) == (5, 9, "TechCrunch", "2023-10-03")
    system = fakes[0]["messages"][0]["content"]
    assert "collection of documents" in system and '"TechCrunch"' in system and "2023-10-03 to 2023-10-03" in system
    assert fakes[1]["kw"] == {"reasoning_effort": "low", "temperature": 0}
    assert "a.md lines 5-9 | TechCrunch | 2023-10-03 | a" in fakes[1]["messages"][1]["content"]
    assert a.cost_usd == pytest.approx(2 * (100 * 0.15 + 10 * 0.60) / 1e6)


def test_unparseable_decomposition_falls_back_to_vector_search(tmp_path, fakes):
    (tmp_path / "n.txt").write_text("plain note without any metadata", encoding="utf-8")
    rs = Redstring(tmp_path)
    rs.index()
    fakes.reply_decomp = "not json"
    a = rs.ask("what does the note say?", style="label")
    assert a.sub_queries is None and len(a.citations) == 1 and a.citations[0].source is None
    assert "Source:  | Published:  | Title: n" in fakes[-1]["messages"][1]["content"]


def test_cited_numbers_and_gpt_oss_markers():
    assert cited_numbers("a [2] b [1][3] c [1, 4] d [x] [5;6]") == [2, 1, 3, 4, 5, 6]
    assert cited_numbers("x【2】 y【1†L64-L70】【7†lines 3‑4】") == [2, 1, 7]
    assert normalize_citations("x【2】 y【1†L64-L70】 z [3]") == "x[2] y[1] z [3]"


def test_no_key_in_store_or_cache_after_index_and_ask(tmp_path, fakes):
    (tmp_path / "a.md").write_text("some text about the chip deal", encoding="utf-8")
    rs = Redstring(tmp_path)
    rs.index()
    rs.ask("chip deal?")
    rs.close()
    files = [p for p in (tmp_path / ".redstring").rglob("*") if p.is_file()]
    assert any(p.suffix == ".db" for p in files) and any(p.parent.name == "cache" for p in files)
    assert all(KEY.encode() not in p.read_bytes() for p in files)


def test_cli_ask_prints_answer_and_sources(tmp_path, fakes, capsys, monkeypatch):
    from redstring import cli
    (tmp_path / "memo.md").write_text("# Memo\nWe renew the contract.", encoding="utf-8")
    Redstring(tmp_path).index()
    fakes.reply_answer = "It is renewed [1]."
    monkeypatch.chdir(tmp_path)
    assert cli.main(["ask", "Is the contract renewed?"]) == 0
    out = capsys.readouterr()
    assert "It is renewed [1]." in out.out and "[1] memo.md:1-2  Memo" in out.out
    assert "Using wandb (openai/gpt-oss-120b)" in out.err and KEY not in out.out + out.err


def test_displayed_answer_text_uses_bracket_markers(tmp_path, fakes, capsys, monkeypatch):
    """gpt-oss writes 【n】 / 【n†Lx-Ly】; the Answer text and the CLI output show [n]."""
    from redstring import cli
    (tmp_path / "memo.md").write_text("# Memo\nWe renew the contract.\nIt runs two years.", encoding="utf-8")
    rs = Redstring(tmp_path)
    rs.index()
    fakes.reply_answer = "It is renewed【1】 for two years【1†L2-L3】."
    a = rs.ask("Is the contract renewed?")
    assert a.text == "It is renewed[1] for two years[1]." and [c.n for c in a.citations] == [1]
    monkeypatch.chdir(tmp_path)
    assert cli.main(["ask", "Is the contract renewed?"]) == 0
    out = capsys.readouterr().out
    assert "It is renewed[1] for two years[1]." in out and "【" not in out
    assert cli.main(["ask", "Is the contract renewed?", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["text"] == "It is renewed[1] for two years[1]."
