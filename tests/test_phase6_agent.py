"""research.phase6_agent loop with scripted model replies (no network): cap, final tool_choice none, error kinds,
grading, decision rules."""
import json

import pytest

pytest.importorskip("mcp")

from redstring.api import Redstring  # noqa: E402
from redstring.tools import Tools  # noqa: E402
from research import phase6_agent as pa  # noqa: E402
from test_graph_tools import graph  # noqa: E402,F401  (fixture)
from test_tools import fakes  # noqa: E402,F401  (fixture)


def script(monkeypatch, replies):
    sent = []

    def call(messages, **params):
        sent.append((json.loads(json.dumps(messages)), params))
        r = replies(len(sent))
        return {"text": r.get("text"), "tool_calls": r.get("calls", []), "cached": True,
                "usage": {"prompt_tokens": 100, "completion_tokens": 10}}
    monkeypatch.setattr(pa, "call", call)
    return sent


def tc(i, name, args):
    return {"id": f"c{i}", "name": name, "arguments": json.dumps(args) if not isinstance(args, str) else args}


def test_tool_loop_runs_tools_then_answers(graph, monkeypatch):
    tools = Tools(Redstring(graph, read_only=True))
    specs = pa.tool_specs(tools, pa.CONDITIONS["C2"])
    assert [s["function"]["name"] for s in specs] == pa.CONDITIONS["C2"]
    assert specs[0]["function"]["parameters"]["additionalProperties"] is False
    sent = script(monkeypatch, lambda n: {1: {"calls": [tc(1, "resolve_entity", {"name": "Acme"}),
                                                        tc(2, "facts_about", {"entity_id": 0}),
                                                        tc(3, "search", "not json"),
                                                        tc(4, "facts_about", {"entity_id": 999})]},
                                          2: {"text": "Beta"}}[n])
    out = pa.agent(tools, specs, "C2", "Who did Acme acquire?")
    assert out["text"] == "Beta" and out["n_tool_calls"] == 4 and out["turns"] == 2
    assert [c["error"] for c in out["tool_calls"]] == [None, "malformed", "malformed", "tool_error"]
    msgs = sent[1][0]
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "tool", "tool", "tool", "tool"]
    assert json.loads(msgs[3]["content"])["entities"][0]["name"] == "Acme"
    assert "tool_choice" not in sent[1][1] and sent[0][1]["tools"] == specs
    g = pa.grade({"question_type": "inference_query", "answer": "Beta"}, out)
    assert g["correct"] and not g["refusal"] and g["prompt_tokens"] == 200


def test_cap_then_final_call_without_tools(graph, monkeypatch):
    tools = Tools(Redstring(graph, read_only=True))
    specs = pa.tool_specs(tools, ["search"])
    sent = script(monkeypatch, lambda n: {"calls": [tc(n * 10 + k, "search", {"query": "acme"}) for k in range(4)]}
                  if n < 3 else {"text": "Insufficient information."})
    out = pa.agent(tools, specs, "C1", "q")
    assert out["n_tool_calls"] == pa.CAP and out["hit_cap"]
    assert sum(c["error"] == "over_cap" for c in out["tool_calls"]) == 2  # 8 asked, 6 run
    assert sent[-1][1]["tool_choice"] == "none" and len(sent) == 3
    g = pa.grade({"question_type": "temporal_query", "answer": "Yes"}, out)
    assert g["false_refusal"] and not g["correct"]


def test_no_tools_condition_sends_no_tool_params(graph, monkeypatch):
    sent = script(monkeypatch, lambda n: {"text": "Yes"})
    pa.agent(None, [], "C0", "q")
    assert sent[0][1] == {} and "search" not in pa.system_prompt("C0")
    assert pa.system_prompt("C1").startswith(pa.system_prompt("C0").split("\n")[0])


def test_decision_rules():
    def s(c1, c2, fr1, fr2, p):
        return {"C1": {"all": {"accuracy": c1, "false_refusal_rate": fr1}},
                "C2": {"all": {"accuracy": c2, "false_refusal_rate": fr2}}, "mcnemar_C2_vs_C1": {"p": p}}
    assert pa.decide(s(0.80, 0.85, 0.05, 0.06, 0.01))["outcome"] == "graph tools help"
    assert pa.decide(s(0.80, 0.85, 0.05, 0.08, 0.01))["outcome"] == "otherwise"  # refusals up 3 points
    assert pa.decide(s(0.85, 0.80, 0.05, 0.05, 0.01))["outcome"] == "graph tools hurt"
    assert pa.decide(s(0.80, 0.84, 0.05, 0.05, 0.2))["outcome"] == "otherwise"


def test_spend_cap_counts_new_calls_and_stops(monkeypatch):
    replies = iter([{"cached": False, "usage": {"prompt_tokens": 1_000_000, "completion_tokens": 0}},
                    {"cached": True, "usage": {"prompt_tokens": 1_000_000, "completion_tokens": 0}}])
    monkeypatch.setattr(pa.llm, "complete", lambda *a, **k: next(replies))
    monkeypatch.setattr(pa, "_spend", {"usd": 0.0, "cap": pa.BUDGET_PRICE[0] + 0.01})
    pa.call([])  # new call: counted
    pa.call([])  # cached: free
    assert pa._spend["usd"] == pytest.approx(pa.BUDGET_PRICE[0])
    pa._spend["usd"] = pa._spend["cap"]
    with pytest.raises(pa.BudgetExceeded):
        pa.call([])
