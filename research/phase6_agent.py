"""Phase 6 Step C: three-way agent test on MultiHop-RAG (docs/phase6_design.md C.1-C.6). One plain tool-calling loop;
tools run in-process through redstring.tools on the Phase 6 claims index. W&B openai/gpt-oss-120b, temperature 0,
reasoning_effort low, every reply cached (llm.complete). Dev split only; the test split is never read.

python -m research.phase6_agent probe                        one W&B call with a tool: does native tool calling work?
python -m research.phase6_agent run --set tuning [--limit N] [--name N]
python -m research.phase6_agent run --set frozen [--name N]  the frozen 200, once

Conditions: C0 no tools; C1 search; C2 search + resolve_entity + facts_about + path_between. get_document in none.
At most CAP tool calls, then one last call with tool_choice="none". Same label rules, parser and exact-match grading.
"""
import argparse
import json
import os
import statistics
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pydantic import ValidationError

from redstring import llm
from redstring.answer import PRICE, SYSTEM, normalize, parse_answer
from redstring.api import Redstring
from redstring.extract_folder import _with_429_wait
from redstring.tools import ToolError, Tools

PROVIDER, MODEL = "wandb", "openai/gpt-oss-120b"  # --provider groq: owner's decision after the W&B quota ran out
PARAMS = {"temperature": 0, "reasoning_effort": "low"}
PROMPT_VERSION = "phase6-agent-v2"  # part of every cache key; bump with any prompt / description / cap change
# v1: tuning run at 85e5e2b. v2: fix pass, search `source` described as a publisher name, not a category
CAP = 6
# Spend cap (owner: hard cap $5 on the Hugging Face run). New calls are counted at BUDGET_PRICE (USD per M input /
# output), set above the listed prices of every host of this model, so the counted spend errs high.
BUDGET_PRICE = (0.40, 0.80)
_spend = {"usd": 0.0, "cap": None}
_spend_lock = threading.Lock()


class BudgetExceeded(RuntimeError):
    pass
WORKERS = 8
DB, FOLDER = Path("data/phase6/multihop_claims.db"), Path("data/multihop_md")
CONDITIONS = {"C0": [], "C1": ["search"], "C2": ["search", "resolve_entity", "facts_about", "path_between"]}
GRAPH = {"resolve_entity", "facts_about", "path_between"}
TYPES = ["comparison_query", "inference_query", "temporal_query", "null_query"]

# Same base and label rules for all three; C1 adds one line about search, C2 one line per graph tool.
SEARCH_LINE = ("Use the search tool to find passages in a collection of news articles; each passage has a source and a "
               "publication date. Answer from what you find.")
GRAPH_LINES = ("resolve_entity: find the entity id of a company or person by name. "
               "facts_about: claims extracted from the articles about one entity, with evidence. "
               "path_between: chains of claims linking two entities.")
SOURCE = {"C0": "Answer the question.", "C1": f"Answer the question. {SEARCH_LINE}",
          "C2": f"Answer the question. {SEARCH_LINE}\n{GRAPH_LINES}"}


def system_prompt(cond: str) -> str:
    return SYSTEM.format(source=SOURCE[cond])


def open_tools() -> Tools:
    return Tools(Redstring(FOLDER, db=DB, read_only=True))


def tool_specs(tools: Tools, names: list[str]) -> list[dict]:
    """OpenAI tool definitions = what the MCP server registers (description and strict JSON schema)."""
    if not names:
        return []
    from redstring.mcp_server import build_server
    registered = {t.name: t for t in build_server(tools)._tool_manager.list_tools()}
    return [{"type": "function", "function": {"name": n, "description": registered[n].description,
                                              "parameters": registered[n].parameters}} for n in names]


def run_tool(tools: Tools, name: str, arguments: str, allowed: list[str]) -> tuple[str, str | None]:
    """(tool message content, error kind: None | malformed | tool_error)."""
    if name not in allowed:
        return json.dumps({"error": f"unknown tool {name!r}"}), "malformed"
    try:
        args = json.loads(arguments or "{}")
        if not isinstance(args, dict):
            raise ValueError("arguments must be a JSON object")
    except ValueError as e:
        return json.dumps({"error": f"arguments are not a JSON object: {e}"}), "malformed"
    try:
        result = getattr(tools, name)(**args)
    except ValidationError as e:
        msg = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
        return json.dumps({"error": f"invalid arguments: {msg}"}), "malformed"
    except ToolError as e:
        return json.dumps({"error": str(e)}), "tool_error"
    return json.dumps(result.model_dump(exclude_none=True), ensure_ascii=False, separators=(",", ":")), None


def call(messages: list[dict], **params) -> dict:
    with _spend_lock:
        if _spend["cap"] is not None and _spend["usd"] >= _spend["cap"]:
            raise BudgetExceeded(f"spend cap ${_spend['cap']:.2f} reached (counted ${_spend['usd']:.4f}); stopped")
    r = _with_429_wait(llm.complete, "answer", messages, prompt_version=PROMPT_VERSION, provider=PROVIDER,
                       model=MODEL, evaluation=True, **PARAMS, **params)
    if not r["cached"]:
        u = r.get("usage") or {}
        with _spend_lock:
            _spend["usd"] += ((u.get("prompt_tokens") or 0) * BUDGET_PRICE[0]
                              + (u.get("completion_tokens") or 0) * BUDGET_PRICE[1]) / 1e6
    return r


def agent(tools: Tools, specs: list[dict], cond: str, question: str) -> dict:
    allowed = [s["function"]["name"] for s in specs]
    messages = [{"role": "system", "content": system_prompt(cond)}, {"role": "user", "content": question}]
    used, log, usage, turns, cached = 0, [], [0, 0], 0, True
    while True:
        final = used >= CAP
        extra = ({"tools": specs} | ({"tool_choice": "none"} if final else {})) if specs else {}
        r = call(messages, **extra)
        turns += 1
        cached &= r["cached"]
        u = r.get("usage") or {}
        usage[0] += u.get("prompt_tokens") or 0
        usage[1] += u.get("completion_tokens") or 0
        calls = r.get("tool_calls") or []
        if not calls or final:
            text = r["text"]
            break
        messages.append({"role": "assistant", "content": r["text"] or "", "tool_calls": [
            {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}}
            for c in calls]})
        for c in calls:
            if used >= CAP:
                content, err = json.dumps({"error": f"tool call limit ({CAP}) reached; answer now"}), "over_cap"
            else:
                used += 1
                content, err = run_tool(tools, c["name"], c["arguments"], allowed)
            log.append({"name": c["name"], "arguments": c["arguments"], "error": err})
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": content})
    return {"text": text, "tool_calls": log, "n_tool_calls": used, "hit_cap": used >= CAP, "turns": turns,
            "prompt_tokens": usage[0], "completion_tokens": usage[1], "cached": cached,
            "tool_call_after_cap": bool(final and calls)}


def grade(q: dict, out: dict) -> dict:
    pred = parse_answer(out["text"])
    answerable = q["question_type"] != "null_query"
    refusal = pred is not None and normalize(pred) == "insufficient"
    p, c = PRICE[MODEL.split(":")[0]]  # list price of the model (W&B), whatever the host
    return {**out, "pred": pred, "parse_failure": pred is None, "refusal": refusal,
            "false_refusal": answerable and refusal,
            "correct": pred is not None and normalize(pred) == normalize(q["answer"]),
            "cost_usd": (out["prompt_tokens"] * p + out["completion_tokens"] * c) / 1e6}


def question_ids(which: str, questions) -> list[int]:
    from research.evaluate import sample_dev
    from research.phase5_grade import multihop_ids
    return multihop_ids(questions) if which == "tuning" else sample_dev(questions, 50)  # dev split only


def mcnemar(a: list[bool], b: list[bool]) -> dict:
    from research.entity_retrieval import mcnemar_p
    only_a = sum(x and not y for x, y in zip(a, b))
    only_b = sum(y and not x for x, y in zip(a, b))
    return {"only_first_correct": only_a, "only_second_correct": only_b, "p": mcnemar_p(only_a, only_b)}


def summarize(rows: list[dict]) -> dict:
    from research.evaluate import bootstrap_ci

    def block(rs: list[dict]) -> dict:
        if not rs:
            return {}
        answerable = [r for r in rs if r["type"] != "null_query"]
        nulls = [r for r in rs if r["type"] == "null_query"]
        tokens = [r["prompt_tokens"] + r["completion_tokens"] for r in rs]
        names = Counter(c["name"] for r in rs for c in r["tool_calls"])
        n_calls = sum(names.values())
        return {
            "n": len(rs), "accuracy": round(sum(r["correct"] for r in rs) / len(rs), 4),
            "ci95": [round(x, 4) for x in bootstrap_ci([float(r["correct"]) for r in rs])],
            "false_refusals": sum(r["false_refusal"] for r in answerable),
            "false_refusal_rate": round(sum(r["false_refusal"] for r in answerable) / len(answerable), 4)
            if answerable else None,
            "null_accuracy": round(sum(r["correct"] for r in nulls) / len(nulls), 4) if nulls else None,
            "tokens_mean": round(statistics.mean(tokens)), "tokens_median": round(statistics.median(tokens)),
            "prompt_tokens": sum(r["prompt_tokens"] for r in rs),
            "completion_tokens": sum(r["completion_tokens"] for r in rs),
            "cost_usd_list_price": round(sum(r["cost_usd"] for r in rs), 4),
            "tool_calls_mean": round(n_calls / len(rs), 3),
            "hit_cap_share": round(sum(r["hit_cap"] for r in rs) / len(rs), 4),
            "tool_share": {k: round(v / n_calls, 4) for k, v in names.most_common()} if n_calls else {},
            "questions_using_graph_share": round(sum(any(c["name"] in GRAPH for c in r["tool_calls"])
                                                     for r in rs) / len(rs), 4),
            "errors": {"malformed_tool_calls": sum(c["error"] == "malformed" for r in rs for c in r["tool_calls"]),
                       "tool_errors_returned": sum(c["error"] == "tool_error" for r in rs for c in r["tool_calls"]),
                       "over_cap_calls": sum(c["error"] == "over_cap" for r in rs for c in r["tool_calls"]),
                       "label_parse_failures": sum(r["parse_failure"] for r in rs)}}

    out = {}
    for cond in CONDITIONS:
        rs = [r for r in rows if r["condition"] == cond]
        if rs:
            out[cond] = {"all": block(rs), **{t: block([r for r in rs if r["type"] == t]) for t in TYPES}}
    by = {(r["condition"], r["id"]): r["correct"] for r in rows}
    ids = sorted({r["id"] for r in rows})
    for a, b in (("C2", "C1"), ("C1", "C0")):
        if all((a, i) in by and (b, i) in by for i in ids):
            out[f"mcnemar_{a}_vs_{b}"] = mcnemar([by[(a, i)] for i in ids], [by[(b, i)] for i in ids])
    return out


def decide(summary: dict) -> dict:
    """C.6 decision rules, fixed in the design before any run (frozen 200 only)."""
    c1, c2 = summary["C1"]["all"], summary["C2"]["all"]
    diff = round((c2["accuracy"] - c1["accuracy"]) * 100, 1)
    p = summary["mcnemar_C2_vs_C1"]["p"]
    fr_up = round((c2["false_refusal_rate"] - c1["false_refusal_rate"]) * 100, 1)
    if diff >= 3 and p < 0.05 and fr_up <= 2:
        outcome = "graph tools help"
    elif -diff >= 3 and p < 0.05:
        outcome = "graph tools hurt"
    else:
        outcome = "otherwise"
    return {"C2_minus_C1_points": diff, "mcnemar_p": p, "false_refusal_change_points": fr_up, "outcome": outcome,
            "power_caveat": "with 200 paired questions only differences of roughly 8+ points are reliably detectable; "
                            "a non-significant result is 'no difference shown', not equivalence"}


def run(which: str, limit: int | None, name: str | None, conditions: list[str]) -> int:
    from research.data import load_multihop_questions
    from research.evaluate import code_commit
    questions = load_multihop_questions()
    ids = question_ids(which, questions)
    if limit:  # a stratified prefix: the first `limit` of each type, for a cost projection
        ids = [i for t in TYPES for i in [j for j in ids if questions[j]["question_type"] == t][:limit]]
    tools = open_tools()
    specs = {c: tool_specs(tools, CONDITIONS[c]) for c in conditions}
    jobs = [(c, i) for c in conditions for i in ids]
    done = [0]
    t0 = time.perf_counter()

    def one(job):
        c, i = job
        q = questions[i]
        out = grade(q, agent(tools, specs[c], c, q["query"]))
        done[0] += 1
        if done[0] % 50 == 0:
            print(f"  {done[0]}/{len(jobs)} ({time.perf_counter() - t0:.0f}s)", file=sys.stderr, flush=True)
        return {"condition": c, "id": i, "type": q["question_type"], "gold": q["answer"], **out}

    with ThreadPoolExecutor(WORKERS) as ex:
        rows = list(ex.map(one, jobs))
    summary = summarize(rows)
    new_cost = sum(r["cost_usd"] for r in rows if not r["cached"])
    result = {"date": time.strftime("%Y-%m-%d"), "code_commit": code_commit(), "set": which, "split": "dev",
              "n_questions": len(ids), "limit_per_type": limit, "conditions": conditions, "provider": PROVIDER,
              "model": MODEL, "params": PARAMS, "prompt_version": PROMPT_VERSION, "cap": CAP,
              "system_prompts": {c: system_prompt(c) for c in conditions},
              "tool_descriptions": {s["function"]["name"]: s["function"]["description"] for s in specs.get("C2", [])},
              "cost_usd_list_price": round(sum(r["cost_usd"] for r in rows), 4),
              "cost_usd_new_calls": round(new_cost, 4), "spend_counted_usd": round(_spend["usd"], 4),
              "spend_cap_usd": _spend["cap"], "budget_price_per_m": BUDGET_PRICE, "summary": summary, "rows": rows}
    if which == "frozen":
        result["decision"] = decide(summary)
    out = Path(f"results/phase6_agent_{name or which}.json")
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("rows", "system_prompts", "tool_descriptions")},
                     indent=1))
    print(f"-> {out}")
    return 0


def probe() -> int:
    """One W&B call offering the search tool: native tool calling works if the reply carries a tool call."""
    tools = open_tools()
    specs = tool_specs(tools, ["search"])
    messages = [{"role": "system", "content": system_prompt("C1")},
                {"role": "user", "content": "Which company did TechCrunch report fired Sam Altman in November 2023?"}]
    r = call(messages, tools=specs)
    calls = r.get("tool_calls") or []
    ok = bool(calls) and calls[0]["name"] == "search" and isinstance(json.loads(calls[0]["arguments"]), dict)
    out = {"date": time.strftime("%Y-%m-%d"), "provider": PROVIDER, "model": MODEL, "params": PARAMS,
           "native_tool_calling": ok, "tool_calls": calls, "finish_reason": r.get("finish_reason"), "text": r["text"],
           "usage": r.get("usage"), "cached": r["cached"], "spend_counted_usd": round(_spend["usd"], 6)}
    name = "phase6_probe.json" if PROVIDER == "wandb" else f"phase6_probe_{PROVIDER}.json"
    out["base_url"] = os.environ.get("REDSTRING_BASE_URL") if PROVIDER == "custom" else None
    Path("results", name).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0 if ok else 1


def main(argv=None) -> int:
    global PROVIDER, MODEL
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("probe")
    r = sub.add_parser("run")
    for x in (pr, r):
        x.add_argument("--provider", choices=["wandb", "groq", "custom"], default="wandb",
                       help="custom = REDSTRING_BASE_URL (Hugging Face router)")
        x.add_argument("--model", default=MODEL, help="e.g. openai/gpt-oss-120b:cerebras (router: pin one host)")
        x.add_argument("--budget", type=float, help="stop when new calls reach this many USD (at BUDGET_PRICE)")
    r.add_argument("--set", choices=["tuning", "frozen"], required=True)
    r.add_argument("--limit", type=int, help="first N questions of each type (cost projection)")
    r.add_argument("--name")
    r.add_argument("--conditions", default="C0,C1,C2")
    a = ap.parse_args(argv)
    PROVIDER, MODEL = a.provider, a.model  # one provider (and host) for the whole run, no fallback
    _spend["cap"] = a.budget
    if a.cmd == "probe":
        return probe()
    return run(a.set, a.limit, a.name, a.conditions.split(","))


if __name__ == "__main__":
    sys.exit(main())
