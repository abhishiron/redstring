"""research.v050_eval with a fake LLM and fake embeddings (test_tools fixtures): pinned host, dev counts, no test ids,
spend cap, projection stop, stop on vector fallback, resume after an interruption. No network, no keys."""
import json
import sqlite3
from types import SimpleNamespace

import pytest

from redstring import llm
from redstring.api import Redstring
from research import phase7, v050_eval as ev
from test_tools import fakes, folder  # noqa: F401  (fixtures; fakes is autouse)


@pytest.fixture
def host(monkeypatch):
    monkeypatch.setenv("REDSTRING_BASE_URL", ev.BASE_URL)


def items(n=6):
    return [{"id": i, "query": f"Was the budget for item {i} approved?", "type": "inference_query",
             "answer": "The budget was approved [1].",  # the fake LLM's answer (test_tools)
             "evidence": [{"fact": f"line {i} of note 0: budget review vendor contract item {i}"}]} for i in range(n)]


def test_pinned_host_is_phase_7s(monkeypatch):
    assert (ev.PROVIDER, ev.MODEL, ev.BASE_URL) == (phase7.PROVIDER, phase7.MODEL, phase7.BASE_URL) == (
        "custom", "openai/gpt-oss-120b:amazon-bedrock", "https://router.huggingface.co/v1")
    with pytest.raises(SystemExit, match="pinned host"):
        ev.check_host({"REDSTRING_BASE_URL": "https://api.groq.com/openai/v1"})
    with pytest.raises(SystemExit, match="TRACING"):
        ev.check_host({"REDSTRING_BASE_URL": ev.BASE_URL, "REDSTRING_TRACING": "1"})
    ev.check_host({"REDSTRING_BASE_URL": ev.BASE_URL})


def test_dev_counts_and_no_test_ids():
    types = [t for t, n in ev.DEV_COUNTS.items() for _ in range(n)]
    ids = list(range(767))
    ev.check_dev(ids, types, test_ids=[1000, 1001])
    with pytest.raises(SystemExit, match="test-split id"):
        ev.check_dev(ids, types, test_ids=[5])
    with pytest.raises(SystemExit, match="expected 767"):
        ev.check_dev(ids[:-1], types[:-1], test_ids=[])
    with pytest.raises(SystemExit, match="expected 767"):
        ev.check_dev(ids, ["null_query"] * 767, test_ids=[])


def test_estimate_is_under_the_cap():
    e = ev.estimate()
    assert e["counted_usd"] < ev.CAP_USD and e["list_usd"] == pytest.approx(1.86, abs=0.01)


def test_all_six_systems_answer_and_spend_is_counted(folder, host, tmp_path, fakes):  # noqa: F811
    rs = Redstring(folder)
    spend = ev.Spend(tmp_path / "spend.json")
    new = 0.0
    for s in ev.SYSTEMS:
        rows = ev.run_system(rs, s, items(3), f"dev_{s}", spend, out=tmp_path, cache_dir=tmp_path / "c", workers=2)
        assert len(rows) == 3 and all(r["error"] is None and r["correct"] for r in rows.values()), rows
        assert {r["retrieval"] for r in rows.values()} == {ev.WANT_RETRIEVAL[s]}
        assert all(r["llm_calls"] == (2 if s in ev.PROFILE else 1) for r in rows.values())
        new += sum((r["prompt_tokens"] * 0.2 + r["completion_tokens"] * 0.8) / 1e6 for r in rows.values()
                   if not r["cached"])
    # counted at $0.20 / $0.80 per M, only for answers not served from the cache (askh: its plan is cached from ask1
    # but counted with its new answer call: conservative)
    assert spend.counted == pytest.approx(new) and spend.counted > 0
    assert json.loads((tmp_path / "spend.json").read_text())["backend_model"] == ev.MODEL


def test_nonnews_rows_record_reached(folder, host, tmp_path):  # noqa: F811
    rs = Redstring(folder)
    item = {"id": "N01", "query": "vendor contract item 7", "type": "exact_term", "answer": "Yes", "accepted": ["yes"],
            "gold": [{"file": "note0.md", "quote": "line 7 of note 0: budget review vendor contract item 7"}]}
    rows = ev.run_system(rs, "hyb", [item], "nonnews_hyb", ev.Spend(tmp_path / "s.json"), out=tmp_path,
                         cache_dir=tmp_path / "c", workers=1)
    assert rows["N01"]["quotes_found"] == [rows["N01"]["reached"]] and isinstance(rows["N01"]["reached"], bool)


def test_spend_cap_stops_before_any_call(folder, host, tmp_path, fakes):  # noqa: F811
    spend = ev.Spend(tmp_path / "spend.json", cap=1.0)
    spend.data["counted_usd"] = 1.0 - ev.RESERVE_USD
    with pytest.raises(ev.BudgetExceeded):
        ev.run_system(Redstring(folder), "vec", items(), "dev_vec", spend, out=tmp_path, cache_dir=tmp_path / "c")
    assert fakes == [] and ev.load_rows(tmp_path / "dev_vec.jsonl") == {}


def test_projection_stop():
    spend = ev.Spend(__import__("pathlib").Path("unused.json"))
    spend.data.update(counted_usd=0.5, by_stage={"dev_vec": 0.5}, new_questions={"dev_vec": 767})
    p = ev.projection(spend, "dev_vec", {"bm25": 779})
    assert p > 0.5
    with pytest.raises(ev.ProjectionStop):
        ev.check_projection(3.6, accepted=False)
    ev.check_projection(3.6, accepted=True)
    ev.check_projection(3.4, accepted=False)


def test_fallback_to_vector_stops_the_run(folder, host, tmp_path, fakes):  # noqa: F811
    db = sqlite3.connect(folder / ".redstring" / "redstring.db")
    db.execute("DROP TABLE chunks_fts")
    db.execute("UPDATE meta SET value = '2' WHERE key = 'schema_version'")
    db.commit()
    db.close()
    rs = Redstring(folder, read_only=True)  # schema 2, not upgraded: no keyword index
    for s in ("bm25", "hyb", "hybs", "askh"):
        with pytest.raises(ev.FallbackStop):
            ev.run_system(rs, s, items(), f"dev_{s}", ev.Spend(tmp_path / "s.json"), out=tmp_path,
                          cache_dir=tmp_path / "c", workers=1)
        assert all(not r for r in [ev.load_rows(tmp_path / f"dev_{s}.jsonl")])
    assert ev.run_system(rs, "ask1", items(2), "dev_ask1", ev.Spend(tmp_path / "s.json"), out=tmp_path,
                         cache_dir=tmp_path / "c", workers=1)  # v0.1 needs no keyword index


def test_ask_rows_take_the_model_name_from_the_server_reply(folder, host, tmp_path, monkeypatch):  # noqa: F811
    """The 2026-12-24 stop: the server names the model without the ':amazon-bedrock' route suffix of the request.
    ask1 / askh must check the reply's name for the plan and the answer call, like the no-plan rows."""
    served = {"name": "openai/gpt-oss-120b"}
    assert served["name"] != ev.MODEL

    def client(provider):
        def create(model, messages, **kw):
            text = (json.dumps({"sub_queries": [{"query": "budget", "entities": [], "sources": [], "dates": []}]})
                    if messages[0]["content"].startswith("You turn a question") else "The budget was approved [1].")
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
                                   usage=SimpleNamespace(model_dump=lambda: {"prompt_tokens": 100,
                                                                             "completion_tokens": 10}),
                                   model=served["name"])
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    monkeypatch.setattr(llm, "_client", client)
    rs, spend = Redstring(folder), ev.Spend(tmp_path / "spend.json")
    for s in ("vec", "ask1", "askh"):  # askh: plan from the cache, answer new; both checked
        rows = ev.run_system(rs, s, items(2), f"dev_{s}", spend, out=tmp_path, cache_dir=tmp_path / "c", workers=1)
        assert all(r["error"] is None and r["backend_model"] == served["name"] for r in rows.values()), rows
    assert spend.data["backend_model"] == served["name"]
    served["name"] = None  # no name in the reply: llm.complete falls back to the requested name, which differs
    with pytest.raises(ev.HostChanged):
        ev.run_system(rs, "ask1", items(3)[2:], "dev_ask1", spend, out=tmp_path, cache_dir=tmp_path / "c2", workers=1)
    with pytest.raises(ev.HostChanged, match="no model name"):
        ev.reply_model([{"backend_model": "a"}, {"backend_model": None}])
    with pytest.raises(ev.HostChanged, match="within one question"):
        ev.reply_model([{"backend_model": "a"}, {"backend_model": "b"}])


def test_resume_after_an_interruption(folder, host, tmp_path, monkeypatch):  # noqa: F811
    calls = []

    def client(interrupt_at):
        def create(model, messages, **kw):
            calls.append(1)
            if interrupt_at and len(calls) >= interrupt_at:
                raise KeyboardInterrupt  # the process dies here; nothing after it runs
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Yes"))],
                                   usage=SimpleNamespace(model_dump=lambda: {"prompt_tokens": 100,
                                                                             "completion_tokens": 10}), model=model)
        return lambda provider: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    rs, spend = Redstring(folder), ev.Spend(tmp_path / "spend.json")
    monkeypatch.setattr(llm, "_client", client(interrupt_at=3))
    with pytest.raises(KeyboardInterrupt):
        ev.run_system(rs, "vec", items(6), "dev_vec", spend, out=tmp_path, cache_dir=tmp_path / "c", workers=1)
    assert sorted(ev.load_rows(tmp_path / "dev_vec.jsonl")) == [0, 1] and len(calls) == 3
    calls.clear()
    monkeypatch.setattr(llm, "_client", client(interrupt_at=None))
    rows = ev.run_system(rs, "vec", items(6), "dev_vec", ev.Spend(tmp_path / "spend.json"), out=tmp_path,
                         cache_dir=tmp_path / "c", workers=1)
    assert sorted(rows) == list(range(6)) and len(calls) == 4  # only the four unanswered questions
    assert ev.Spend(tmp_path / "spend.json").counted == pytest.approx(6 * (100 * 0.2 + 10 * 0.8) / 1e6)


def test_error_rows_are_retried(folder, host, tmp_path, monkeypatch):  # noqa: F811
    path = tmp_path / "dev_vec.jsonl"
    path.write_text(json.dumps({"id": 0, "type": "inference_query", "gold": "Yes", "error": "APIError: x"}) + "\n")
    rows = ev.run_system(Redstring(folder), "vec", items(1), "dev_vec", ev.Spend(tmp_path / "s.json"), out=tmp_path,
                         cache_dir=tmp_path / "c", workers=1)
    assert rows[0]["error"] is None and rows[0]["correct"]


def test_backend_change_stops(tmp_path):
    spend = ev.Spend(tmp_path / "s.json")
    spend.backend("openai/gpt-oss-120b")
    with pytest.raises(ev.HostChanged):
        spend.backend("other/model")
