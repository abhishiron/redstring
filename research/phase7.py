"""Phase 7: final evaluation on the held-out MultiHop-RAG test split (docs/phase7_design.md, approved 2026-12-20).

python -m research.phase7 dev-check         dev 200 only: ASK and C1 replayed cache-only + CB, VEC, V02, ORC live
python -m research.phase7 freeze            record the frozen commit and prompt hashes (results/phase7_freeze.json)
python -m research.phase7 run --split test  the test run, once (refuses unless the code equals the freeze commit)
python -m research.phase7 analyze           every metric, test and table from the result files (no model call)

One host for everything: Hugging Face router, custom provider, openai/gpt-oss-120b:amazon-bedrock, temperature 0,
reasoning_effort low, no fallback. Every reply cached, one cache directory per run (section 3).
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from math import comb
from pathlib import Path

import numpy as np

TYPES = ["comparison_query", "inference_query", "temporal_query", "null_query"]
SHORT = {"comparison_query": "comparison", "inference_query": "inference", "temporal_query": "temporal",
         "null_query": "null"}
TEST_COUNTS = {"comparison_query": 599, "inference_query": 571, "temporal_query": 408, "null_query": 211}
PROVIDER, MODEL = "custom", "openai/gpt-oss-120b:amazon-bedrock"
BASE_URL = "https://router.huggingface.co/v1"
LIST_PRICE = (0.15, 0.60)  # USD per M input / output (amazon-bedrock listing = W&B list price)
COUNT_PRICE = (0.20, 0.80)  # a third above list: what the spend cap counts (change 2)
CAP_USD = 12.0
WORKERS = 8
K, BUDGET = 12, 2000
MAIN, SECONDARY = ["cb", "vec", "ask"], ["v02", "c1", "orc"]
RESULTS = Path("results")
CACHE_ROOT = Path(".redstring/cache_phase7")
SPEND = RESULTS / "phase7_spend.json"
FREEZE = RESULTS / "phase7_freeze.json"
TRANSIENT_WAITS, TRANSIENT_SLEEP = 20, 30
# dev-based list-price cost per question (design section 11), for the projection of the secondary rows
EST_PER_Q = {"cb": 0.00007, "vec": 0.00035, "ask": 0.00056, "v02": 0.00057, "c1": 0.00088, "orc": 0.00012}

_lock = threading.RLock()  # save_spend is called while the progress print holds it


class BudgetExceeded(RuntimeError):
    pass


# ---------- spend ----------

def load_spend() -> dict:
    return json.loads(SPEND.read_text(encoding="utf-8")) if SPEND.exists() else {"counted_usd": 0.0, "by_stage": {}}


def count_spend(spend: dict, stage: str, prompt_tokens: int, completion_tokens: int):
    usd = (prompt_tokens * COUNT_PRICE[0] + completion_tokens * COUNT_PRICE[1]) / 1e6
    with _lock:
        spend["counted_usd"] += usd
        spend["by_stage"][stage] = spend["by_stage"].get(stage, 0.0) + usd


def save_spend(spend: dict):
    with _lock:
        SPEND.write_text(json.dumps(spend, indent=1), encoding="utf-8")


def check_cap(spend: dict):
    if spend["counted_usd"] >= CAP_USD:
        raise BudgetExceeded(f"spend cap ${CAP_USD} reached (counted ${spend['counted_usd']:.4f}); stopped")


# ---------- pure helpers (unit-tested) ----------

def mcnemar_p(b: int, c: int) -> float:
    """Exact two-sided McNemar (same as research.phase5_bench / scripts/compare_runs.py)."""
    n = b + c
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0


def mcnemar(a: list[bool], b: list[bool]) -> dict:
    only_a = sum(x and not y for x, y in zip(a, b, strict=True))
    only_b = sum(y and not x for x, y in zip(a, b, strict=True))
    return {"only_first": only_a, "only_second": only_b, "p": mcnemar_p(only_a, only_b)}


def resamples(n: int, reps: int = 10_000, seed: int = 0) -> np.ndarray:
    """Bootstrap index matrix (reps x n); the same matrix for both systems makes a CI paired."""
    return np.random.default_rng(seed).integers(0, n, size=(reps, n))


def ci(values: np.ndarray, idx: np.ndarray) -> list[float]:
    means = values[idx].mean(axis=1)
    return [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]


def squash(s: str) -> str:
    """research.recall._squash: the fact-recall rule of Phases 3-5."""
    return s.replace(" ", "").replace("\n", "")


def oracle_parts(evidence: list[dict]) -> list[str]:
    """Gold evidence in the label-mode context format VEC uses (answer.pack), no budget cut."""
    from redstring.answer import pack
    return pack([{"source": e["source"], "published_at": e["published_at"], "title": e["title"], "text": e["fact"]}
                 for e in evidence], None)


def attribute(row: dict) -> str | None:
    """Failure category of one row (design section 6), None if correct. Order: 0 unparsed, 1 null, 2 retrieval miss,
    3 wrong abstention, 4 reasoning / answer error."""
    if row["correct"]:
        return None
    if row["pred"] is None:
        return "unparsed"
    if row["type"] == "null_query":
        return "wrong_answer_on_null"
    if not set(row["gold_docs"]) <= set(row["context_docs"] or []):
        return "retrieval_miss_refused" if row["refused"] else "retrieval_miss_wrong_label"
    return "wrong_abstention" if row["refused"] else "reasoning_error"


def check_counts(counts: dict) -> None:
    if dict(counts) != TEST_COUNTS:
        raise SystemExit(f"Test split type counts {dict(counts)} != design {TEST_COUNTS}; stopped before any call")


# ---------- running ----------

def code_commit() -> str:
    from research.evaluate import code_commit as cc
    return cc()


def _transient():
    import openai
    from redstring.llm import EmptyResponse
    return (openai.RateLimitError, openai.InternalServerError, openai.APIConnectionError, openai.APITimeoutError,
            EmptyResponse)


def with_retries(fn, *a, **kw):
    """Section 2 rule 1: wait out transient errors, up to 20 waits of 30 s; the request never changes."""
    errs = _transient()
    for attempt in range(TRANSIENT_WAITS + 1):
        try:
            return fn(*a, **kw)
        except errs as e:
            if attempt == TRANSIENT_WAITS:
                raise
            print(f"  transient error ({attempt + 1}): {str(e)[:160]}", file=sys.stderr, flush=True)
            time.sleep(TRANSIENT_SLEEP)


class Ctx:
    """Data and systems, built once."""

    def __init__(self):
        from redstring import llm
        from research.data import load_multihop_corpus, load_multihop_questions
        if os.environ.get("REDSTRING_BASE_URL") != BASE_URL:
            raise SystemExit(f"REDSTRING_BASE_URL must be {BASE_URL} (one pinned host); run scripts/load_env.ps1")
        if os.environ.get("REDSTRING_TRACING"):
            raise SystemExit("REDSTRING_TRACING is set: Phase 7 runs untraced")
        self.llm = llm
        self.questions = load_multihop_questions()
        self.corpus = load_multihop_corpus()
        self.url_to_doc = {d["url"]: i for i, d in enumerate(self.corpus)}
        self._vec = self._rs = self._tools = None

    def gold_docs(self, q) -> list[int]:
        return sorted({self.url_to_doc[e["url"]] for e in q["evidence_list"]})

    def vec(self):
        if self._vec is None:
            from research.vector_index import VectorIndex
            self._vec = VectorIndex(self.corpus)
        return self._vec

    def rs(self):
        if self._rs is None:
            from research.phase5_bench import _rs
            self._rs = _rs("words-v1")
        return self._rs

    def tools(self):
        if self._tools is None:
            from research import phase6_agent
            self._tools = phase6_agent.open_tools()
            self._specs = phase6_agent.tool_specs(self._tools, phase6_agent.CONDITIONS["C1"])
        return self._tools


def _facts(q, context_text: str) -> list[bool]:
    t = squash(context_text)
    return [squash(e["fact"]) in t for e in q["evidence_list"]]


def one(ctx: Ctx, system: str, i: int, cache_dir: Path, spend: dict, stage: str) -> dict:
    from redstring.answer import LABEL_PROMPT_VERSION, LABEL_SYSTEM, TEMPERATURE, is_refusal, normalize, pack, \
        parse_answer
    check_cap(spend)
    q = ctx.questions[i]
    t0 = time.perf_counter()
    calls, cached, ctx_docs, facts, extra = 1, True, None, None, {}
    if system in ("cb", "vec"):
        from research.evaluate import answer
        mode = "closed_book" if system == "cb" else "vector"
        r = with_retries(answer, mode, q["query"], PROVIDER, ctx.vec() if system == "vec" else None, k=K,
                         budget=BUDGET, model=MODEL)
        text, cached, u = r["text"], r["cached"], r["usage"] or {}
        pt, ct = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
        backend = r.get("backend_model") or r["model"]
        if system == "vec":
            ctx_docs = r["context_docs"]
            facts = _facts(q, "\n\n".join(pack(ctx.vec().search(q["query"], K), BUDGET)))
        if not cached:
            count_spend(spend, stage, pt, ct)
    elif system in ("ask", "v02"):
        rs = ctx.rs()
        a = _ask(rs, q["query"], system, cache_dir)
        text, cached = a.text, a.cached
        pt = sum((u or {}).get("prompt_tokens") or 0 for u in a.usage.values())
        ct = sum((u or {}).get("completion_tokens") or 0 for u in a.usage.values())
        calls, backend = len(a.usage), a.model
        ctx_docs = sorted({int(c.path.split(".")[0]) for c in a.citations})
        facts = _facts(q, "\n\n".join(a.context))
        extra = {"sub_queries": a.sub_queries}
        if not cached:
            count_spend(spend, stage, pt, ct)
    elif system == "c1":
        from research import phase6_agent as pa
        tools = ctx.tools()
        out = with_retries(pa.agent, tools, ctx._specs, "C1", q["query"])  # spend counted by phase6_agent.call
        text, cached, pt, ct, calls = out["text"], out["cached"], out["prompt_tokens"], out["completion_tokens"], \
            out["turns"]
        backend = MODEL
        docs = set()
        for c in out["tool_calls"]:  # documents the agent saw: re-run its searches locally (no model call)
            if c["name"] == "search" and c["error"] is None:
                res = tools.search(**json.loads(c["arguments"] or "{}"))
                docs |= {int(p.doc_id.split(".")[0]) for p in res.passages}
        ctx_docs = sorted(docs)
        extra = {"n_tool_calls": out["n_tool_calls"], "hit_cap": out["hit_cap"],
                 "tool_errors": sum(c["error"] == "tool_error" for c in out["tool_calls"]),
                 "malformed": sum(c["error"] == "malformed" for c in out["tool_calls"])}
    elif system == "orc":
        parts = oracle_parts(q["evidence_list"])
        msgs = [{"role": "system", "content": LABEL_SYSTEM},
                {"role": "user", "content": "Context:\n" + "\n\n".join(parts) + f"\n\nQuestion: {q['query']}"}]
        r = with_retries(ctx.llm.complete, "answer", msgs, prompt_version=LABEL_PROMPT_VERSION, evaluation=True,
                         provider=PROVIDER, model=MODEL, reasoning_effort="low", temperature=TEMPERATURE)
        text, cached, u = r["text"], r["cached"], r["usage"] or {}
        pt, ct = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
        backend = r.get("backend_model") or r["model"]
        ctx_docs, facts = ctx.gold_docs(q), [True] * len(q["evidence_list"])
        if not cached:
            count_spend(spend, stage, pt, ct)
    else:
        raise ValueError(system)
    pred = parse_answer(text)
    return {"id": i, "type": q["question_type"], "gold": q["answer"], "raw": text, "pred": pred,
            "correct": pred is not None and normalize(pred) == normalize(q["answer"]),
            "refused": pred is not None and is_refusal(pred), "gold_docs": ctx.gold_docs(q),
            "context_docs": ctx_docs, "facts_present": facts, "prompt_tokens": pt, "completion_tokens": ct,
            "llm_calls": calls, "wall_ms": round((time.perf_counter() - t0) * 1000), "cached": cached,
            "backend_model": backend, "error": None, **extra}


def _ask(rs, query: str, system: str, cache_dir: Path):
    rs.cache_dir = cache_dir
    return with_retries(rs.ask, query, style="label", provider=PROVIDER, model=MODEL, decompose_prompt="v2",
                        profile="v0.1" if system == "ask" else "v0.2")


def run_system(ctx: Ctx, system: str, ids: list[int], cache_dir: Path, spend: dict, stage: str) -> list[dict]:
    """All questions of one system and run; a question that still fails after the retries gets an error row."""
    from research import phase6_agent as pa
    ctx.llm.CACHE_DIR = cache_dir  # read by llm.complete at call time (evaluate.answer, phase6_agent, oracle)
    pa.PROVIDER, pa.MODEL, pa.BUDGET_PRICE = PROVIDER, MODEL, COUNT_PRICE
    if system == "c1":  # phase6_agent.call counts new calls at COUNT_PRICE and stops at the remaining cap
        ctx.tools()
        pa._spend["usd"], pa._spend["cap"] = 0.0, CAP_USD - spend["counted_usd"]
    if system in ("ask", "v02"):
        ctx.rs()
    if system == "vec":
        ctx.vec()
    done, t0 = [0], time.perf_counter()

    def job(i):
        try:
            row = one(ctx, system, i, cache_dir, spend, stage)
        except (BudgetExceeded, pa.BudgetExceeded) as e:
            raise BudgetExceeded(str(e)) from e
        except Exception as e:  # noqa: BLE001 - recorded per question, retried on the next session (section 2)
            q = ctx.questions[i]
            row = {"id": i, "type": q["question_type"], "gold": q["answer"], "raw": None, "pred": None,
                   "correct": False, "refused": False, "gold_docs": ctx.gold_docs(q), "context_docs": None,
                   "facts_present": None, "prompt_tokens": 0, "completion_tokens": 0, "llm_calls": 0, "wall_ms": 0,
                   "cached": False, "backend_model": None, "error": f"{type(e).__name__}: {str(e)[:300]}"}
        with _lock:
            done[0] += 1
            if done[0] % 100 == 0:
                print(f"  {stage}: {done[0]}/{len(ids)} ({time.perf_counter() - t0:.0f}s, counted "
                      f"${spend['counted_usd']:.3f})", file=sys.stderr, flush=True)
                save_spend(spend)
        return row

    try:
        with ThreadPoolExecutor(WORKERS) as ex:
            rows = list(ex.map(job, ids))
    finally:
        if system == "c1":
            with _lock:
                spend["counted_usd"] += pa._spend["usd"]
                spend["by_stage"][stage] = spend["by_stage"].get(stage, 0.0) + pa._spend["usd"]
            pa._spend["usd"], pa._spend["cap"] = 0.0, None
        save_spend(spend)
    backends = {r["backend_model"] for r in rows if r["backend_model"]}
    if len(backends) > 1:
        raise SystemExit(f"{stage}: backend model changed mid-run {backends}; section 2 rule 4")
    return rows


def write_rows(path: Path, meta: dict, rows: list[dict], prev: dict | None):
    errors = [r["id"] for r in rows if r["error"]]
    fails = dict((prev or {}).get("meta", {}).get("error_sessions", {}))
    for i in errors:
        fails[str(i)] = fails.get(str(i), 0) + 1
    for i in list(fails):
        if int(i) not in errors:
            del fails[i]
    meta = {**meta, "sessions": (prev or {}).get("meta", {}).get("sessions", 0) + 1, "error_sessions": fails,
            "errors": len(errors), "uncached_calls_this_session": sum(not r["cached"] for r in rows)}
    path.write_text(json.dumps({"meta": meta, "rows": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
    acc = sum(r["correct"] for r in rows) / len(rows)
    print(f"-> {path}: accuracy {acc:.1%}, errors {len(errors)}", flush=True)
    return errors, fails


def meta_for(system: str, split: str, run: int, cache_dir: Path) -> dict:
    from redstring.answer import LABEL_SYSTEM
    return {"system": system, "split": split, "run": run, "provider": PROVIDER, "base_url": BASE_URL,
            "model": MODEL, "temperature": 0, "reasoning_effort": "low", "cache_dir": str(cache_dir),
            "code_commit": code_commit(), "date": time.strftime("%Y-%m-%d"),
            "label_system_sha256": __import__("hashlib").sha256(LABEL_SYSTEM.encode()).hexdigest()}


# ---------- dev check (step 3) ----------

def dev_check() -> int:
    from research.evaluate import sample_dev
    ctx = Ctx()
    ids = sample_dev(ctx.questions, 50)
    spend = load_spend()
    out = {"date": time.strftime("%Y-%m-%d"), "code_commit": code_commit(), "split": "dev", "set": "frozen 200"}
    # replay, cache-only, against the caches of the existing same-host runs
    os.environ["REDSTRING_CACHE_ONLY"] = "1"
    base = Path(".redstring/cache")
    ref_ask = {r["id"]: r for r in json.loads(Path("results/phase5/label_ask_v0.1_hf_bedrock.json")
                                               .read_text(encoding="utf-8"))["rows"]}
    ref_c1 = {r["id"]: r for r in json.loads(Path("results/phase6_agent_frozen200.json").read_text(encoding="utf-8"))
              ["rows"] if r["condition"] == "C1"}
    for system, ref in (("ask", ref_ask), ("c1", ref_c1)):
        rows = run_system(ctx, system, ids, base, spend, f"dev_replay_{system}")
        misses = [r["id"] for r in rows if r["error"] or not r["cached"]]
        same = sum(r["pred"] == ref[r["id"]]["pred"] for r in rows)
        out[f"replay_{system}"] = {"n": len(rows), "cache_hits": len(rows) - len(misses), "misses": misses[:20],
                                   "same_labels": same, "accuracy": sum(r["correct"] for r in rows) / len(rows),
                                   "passed": not misses and same == len(rows)}
    os.environ.pop("REDSTRING_CACHE_ONLY")
    out["replay_passed"] = out["replay_ask"]["passed"] and out["replay_c1"]["passed"]
    print(json.dumps({k: v for k, v in out.items()}, indent=1), flush=True)
    if not out["replay_passed"]:
        (RESULTS / "phase7_dev_check.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
        print("replay FAILED: fix the runner before anything else", file=sys.stderr)
        return 1
    # live, one run, own cache directory
    live = CACHE_ROOT / "dev"
    for system in ("cb", "vec", "v02", "orc"):
        sid = [i for i in ids if system != "orc" or ctx.questions[i]["question_type"] != "null_query"]
        rows = run_system(ctx, system, sid, live, spend, f"dev_{system}")
        out[f"live_{system}"] = {"n": len(rows), "errors": sum(bool(r["error"]) for r in rows),
                                 **summarize_run(rows)}
    out["spend_counted_usd"] = round(spend["counted_usd"], 4)
    (RESULTS / "phase7_dev_check.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


def summarize_run(rows: list[dict]) -> dict:
    by = {t: [r for r in rows if r["type"] == t] for t in TYPES}
    per = {SHORT[t]: round(sum(r["correct"] for r in rs) / len(rs), 4) for t, rs in by.items() if rs}
    return {"accuracy": round(sum(r["correct"] for r in rows) / len(rows), 4),
            "type_average": round(sum(per.values()) / len(per), 4), "per_type": per,
            "prompt_tokens": sum(r["prompt_tokens"] for r in rows),
            "completion_tokens": sum(r["completion_tokens"] for r in rows)}


# ---------- freeze (step 4) ----------

def freeze() -> int:
    from redstring.answer import LABEL_SYSTEM, SOURCE, SYSTEM
    from redstring.decompose import SYSTEM_V2
    from research import phase6_agent as pa
    import hashlib
    st = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no", "src", "research", "scripts",
                         "tests"], capture_output=True, text=True).stdout.strip()
    if st:
        raise SystemExit(f"Uncommitted changes in code; commit first:\n{st}")
    h = lambda s: hashlib.sha256(s.encode()).hexdigest()  # noqa: E731
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    out = {"date": time.strftime("%Y-%m-%d %H:%M"), "commit": commit, "provider": PROVIDER, "base_url": BASE_URL,
           "model": MODEL, "prompts_sha256": {
               "label_answer (baseline-v2-vector)": h(LABEL_SYSTEM),
               "closed_book (baseline-v2-closed_book)": h(SYSTEM.format(source=SOURCE["closed_book"])),
               "decompose-v2": h(SYSTEM_V2), "agent C1 (phase6-agent-v2)": h(pa.system_prompt("C1"))},
           "agent_prompt_version": pa.PROMPT_VERSION, "agent_cap": pa.CAP}
    FREEZE.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


# ---------- test run (step 5) ----------

def guard_test():
    if not FREEZE.exists():
        raise SystemExit("No results/phase7_freeze.json: freeze first")
    commit = json.loads(FREEZE.read_text(encoding="utf-8"))["commit"]
    diff = subprocess.run(["git", "diff", "--quiet", commit, "--", "src", "research", "scripts"])
    if diff.returncode != 0:
        raise SystemExit(f"src/, research/ or scripts/ differ from the freeze commit {commit}; refusing")
    return commit


def run_test(stop_after_r1: bool) -> int:
    from research.data import load_split
    commit = guard_test()
    ctx = Ctx()
    ids = load_split()["test"]  # loaded once, here
    check_counts(Counter(ctx.questions[i]["question_type"] for i in ids))
    print(f"test split: {len(ids)} questions, counts ok, freeze commit {commit}", flush=True)
    spend = load_spend()
    answerable = [i for i in ids if ctx.questions[i]["question_type"] != "null_query"]

    def do(system, run, sid):
        cache = CACHE_ROOT / f"test_r{run}"
        path = RESULTS / f"phase7_test_{system}_r{run}.json"
        prev = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        if prev and not prev["meta"]["errors"]:
            print(f"{path} complete; skipped", flush=True)
            return prev["rows"]
        rows = run_system(ctx, system, sid, cache, spend, f"test_{system}_r{run}")
        errors, fails = write_rows(path, meta_for(system, "test", run, cache), rows, prev)
        if errors:
            permanent = [i for i, n in fails.items() if n >= 2]
            if len(permanent) > 0.01 * len(sid):
                raise SystemExit(f"{system} r{run}: {len(permanent)} questions failed in 2 sessions (> 1%): run "
                                 f"invalid, section 2 rule 4")
            if len(permanent) < len(errors):
                raise SystemExit(f"{system} r{run}: {len(errors)} questions failed; rerun the same command to retry "
                                 f"them (section 2 rule 3)")
        return rows

    r1_before = spend["counted_usd"]
    for system in MAIN:
        do(system, 1, ids)
    proj_path = RESULTS / "phase7_projection.json"
    if not proj_path.exists():
        r1 = sum(v for k, v in spend["by_stage"].items() if k in {f"test_{s}_r1" for s in MAIN})
        est_r1 = sum(EST_PER_Q[s] for s in MAIN) * len(ids) * COUNT_PRICE[0] / LIST_PRICE[0]
        ratio = r1 / est_r1 if est_r1 else 1.0
        sec = (EST_PER_Q["v02"] * len(ids) + EST_PER_Q["c1"] * len(ids) + EST_PER_Q["orc"] * len(answerable)) \
            * COUNT_PRICE[0] / LIST_PRICE[0] * ratio
        projection = spend["counted_usd"] + 2 * r1 + sec
        proj = {"date": time.strftime("%Y-%m-%d %H:%M"), "counted_so_far": round(spend["counted_usd"], 4),
                "r1_main_counted": round(r1, 4), "r1_main_dev_estimate_counted": round(est_r1, 4),
                "actual_over_estimate": round(ratio, 3), "secondary_estimate_counted": round(sec, 4),
                "projected_total_counted": round(projection, 4), "cap": CAP_USD,
                "continue": projection < CAP_USD, "r1_spend_before": round(r1_before, 4)}
        proj_path.write_text(json.dumps(proj, indent=1), encoding="utf-8")
        print(json.dumps(proj, indent=1), flush=True)
        if not proj["continue"]:
            print("Projection above the cap: stopped before r2; ask the owner.", flush=True)
            return 2
    elif not json.loads(proj_path.read_text(encoding="utf-8"))["continue"]:
        print("Projection was above the cap; waiting for the owner's decision.", flush=True)
        return 2
    if stop_after_r1:
        return 0
    for run in (2, 3):
        for system in MAIN:
            do(system, run, ids)
    do("v02", 1, ids)
    do("c1", 1, ids)
    do("orc", 1, answerable)
    print(f"done; counted spend ${spend['counted_usd']:.4f}", flush=True)
    return 0


# ---------- analysis (step 6; no model calls) ----------

def _load(system: str, run: int) -> list[dict] | None:
    p = RESULTS / f"phase7_test_{system}_r{run}.json"
    return sorted(json.loads(p.read_text(encoding="utf-8"))["rows"], key=lambda r: r["id"]) if p.exists() else None


PREDICTED = {  # design section 8 (overall natural mix and per type, percent)
    "cb": {"overall": (44, 56), "comparison": (15, 35), "inference": (80, 93), "temporal": (25, 42), "null": (50, 70)},
    "vec": {"overall": (61, 72), "comparison": (40, 58), "inference": (90, 98), "temporal": (33, 50), "null": (80, 95)},
    "ask": {"overall": (80, 89), "comparison": (65, 82), "inference": (92, 99), "temporal": (70, 87), "null": (80, 94)},
    "v02": {"overall": (80, 89)},
    "c1": {"overall": (64, 77), "comparison": (52, 70), "inference": (88, 98), "temporal": (55, 75), "null": (40, 65)},
    "orc": {"answerable": (85, 97)},
}


def analyze() -> int:
    runs = {s: [r for r in (_load(s, k) for k in (1, 2, 3)) if r] for s in MAIN + SECONDARY}
    runs = {s: v for s, v in runs.items() if v}
    ids = [r["id"] for r in runs["ask"][0]]
    types = {r["id"]: r["type"] for r in runs["ask"][0]}
    out = {"date": time.strftime("%Y-%m-%d"), "freeze": json.loads(FREEZE.read_text(encoding="utf-8")),
           "spend": load_spend(), "n": len(ids), "systems": {}, "comparisons": {}, "hypotheses": {},
           "attribution": {}, "contamination": {}, "predicted": {}}
    idx_cache: dict = {}

    def idx_for(sub: tuple):
        if sub not in idx_cache:
            idx_cache[sub] = resamples(len(sub))
        return idx_cache[sub]

    def subset(name: str) -> list[int]:
        if name == "all":
            return ids
        if name == "answerable":
            return [i for i in ids if types[i] != "null_query"]
        return [i for i in ids if SHORT[types[i]] == name]

    def mean_correct(system: str, sub: list[int]) -> np.ndarray:
        rs = runs[system]
        maps = [{r["id"]: r["correct"] for r in run} for run in rs]
        return np.array([sum(m[i] for m in maps) / len(maps) for i in sub], dtype=float)

    def has(system, sub):
        return all(i in {r["id"] for r in runs[system][0]} for i in sub)

    subsets = ["all", "answerable", "comparison", "inference", "temporal", "null"]
    for s, rs in runs.items():
        block = {"runs": len(rs)}
        for name in subsets:
            sub = subset(name)
            if not has(s, sub):
                continue
            vals = mean_correct(s, sub)
            per_run = [float(np.mean([{r["id"]: r["correct"] for r in run}[i] for i in sub])) for run in rs]
            block[name] = {"n": len(sub), "accuracy": float(vals.mean()), "ci95": ci(vals, idx_for(tuple(sub))),
                           "per_run": per_run, "min": min(per_run), "max": max(per_run),
                           "sd": statistics.stdev(per_run) if len(per_run) > 1 else None}
        tav = [block[t]["accuracy"] for t in ("comparison", "inference", "temporal", "null") if t in block]
        if len(tav) == 4:  # type average with a CI from the same resampling, per type
            sub = ids
            vals = mean_correct(s, sub)
            tmask = {t: np.array([SHORT[types[i]] == t for i in sub]) for t in ("comparison", "inference",
                                                                                  "temporal", "null")}
            idx = idx_for(tuple(sub))
            bs = vals[idx]
            ta = np.mean([np.nanmean(np.where(tmask[t][idx], bs, np.nan), axis=1) for t in tmask], axis=0)
            per_run_ta = [float(np.mean([np.mean([{r["id"]: r["correct"] for r in run}[i] for i in subset(t)])
                                         for t in tmask])) for run in rs]
            block["type_average"] = {"accuracy": float(np.mean(tav)),
                                     "ci95": [float(np.percentile(ta, 2.5)), float(np.percentile(ta, 97.5))],
                                     "per_run": per_run_ta}
        all_rows = [r for run in rs for r in run]
        ans = [r for r in all_rows if r["type"] != "null_query"]
        nul = [r for r in all_rows if r["type"] == "null_query"]
        block["false_refusal_rate"] = sum(r["refused"] for r in ans) / len(ans) if ans else None
        block["null_accuracy"] = sum(r["correct"] for r in nul) / len(nul) if nul else None
        block["unparsed"] = sum(r["pred"] is None for r in all_rows) / len(rs)
        block["errors"] = sum(bool(r["error"]) for r in all_rows)
        pt = [r["prompt_tokens"] for r in all_rows]
        ct = [r["completion_tokens"] for r in all_rows]
        cost = [(a * LIST_PRICE[0] + b * LIST_PRICE[1]) / 1e6 for a, b in zip(pt, ct)]
        wall = sorted(r["wall_ms"] for r in all_rows if r["wall_ms"])
        block["tokens"] = {"prompt_mean": statistics.mean(pt), "completion_mean": statistics.mean(ct),
                           "total_median": statistics.median([a + b for a, b in zip(pt, ct)]),
                           "llm_calls_mean": statistics.mean(r["llm_calls"] for r in all_rows)}
        block["cost_per_question_list"] = statistics.mean(cost)
        block["cost_per_correct_list"] = sum(cost) / max(sum(r["correct"] for r in all_rows), 1)
        block["latency_ms"] = {"median": statistics.median(wall), "p90": wall[int(0.9 * len(wall)) - 1]} if wall \
            else None
        if s == "c1":
            block["tool_calls_mean"] = statistics.mean(r.get("n_tool_calls", 0) for r in all_rows)
            block["hit_cap_share"] = sum(bool(r.get("hit_cap")) for r in all_rows) / len(all_rows)
            block["tool_errors"] = sum(r.get("tool_errors", 0) for r in all_rows)
            block["malformed_tool_calls"] = sum(r.get("malformed", 0) for r in all_rows)
        if len(rs) > 1:
            preds = [{r["id"]: r["pred"] for r in run} for run in rs]
            block["questions_label_changed"] = sum(len({p[i] for p in preds}) > 1 for i in ids
                                                   if all(i in p for p in preds))
        out["systems"][s] = block
    # incremental cost per extra correct answer
    for a in ("ask", "v02", "c1"):
        for b in ("vec", "cb"):
            if a in out["systems"] and b in out["systems"]:
                da = out["systems"][a]["all"]["accuracy"] - out["systems"][b]["all"]["accuracy"]
                dc = out["systems"][a]["cost_per_question_list"] - out["systems"][b]["cost_per_question_list"]
                out["systems"][a][f"incremental_cost_per_extra_correct_vs_{b}"] = dc / da if da > 0 else None
    # paired differences and McNemar
    pairs = [("ask", "vec"), ("ask", "cb"), ("ask", "c1"), ("ask", "v02"), ("orc", "ask"), ("orc", "vec"),
             ("orc", "c1")]
    for a, b in pairs:
        if a not in runs or b not in runs:
            continue
        comp = {}
        for name in subsets:
            sub = subset(name)
            if not (has(a, sub) and has(b, sub)):
                continue
            d = mean_correct(a, sub) - mean_correct(b, sub)
            entry = {"n": len(sub), "diff": float(d.mean()), "ci95": ci(d, idx_for(tuple(sub)))}
            if a == "ask" and b in ("vec", "cb", "c1"):
                tests = []
                for k, ra in enumerate(runs[a]):
                    rb = runs[b][k] if b != "c1" else runs[b][0]
                    ma, mb = {r["id"]: r["correct"] for r in ra}, {r["id"]: r["correct"] for r in rb}
                    tests.append({"pair": f"r{k + 1}-" + (f"r{k + 1}" if b != "c1" else "C1"),
                                  **mcnemar([ma[i] for i in sub], [mb[i] for i in sub])})
                entry["mcnemar"] = tests
            comp[name] = entry
        out["comparisons"][f"{a}_vs_{b}"] = comp

    def hyp(key, name, alpha):
        c = out["comparisons"].get(key, {}).get(name)
        if not c:
            return {"status": "not run"}
        ok = all(t["p"] < alpha and t["only_first"] > t["only_second"] for t in c["mcnemar"]) and c["ci95"][0] > 0
        return {"subset": name, "alpha": alpha, "diff": c["diff"], "ci95": c["ci95"],
                "mcnemar": c["mcnemar"], "status": "confirmed" if ok else "not shown"}
    out["hypotheses"] = {"H1 ASK beats VEC overall": hyp("ask_vs_vec", "all", 0.05),
                         "H2 ASK beats VEC on comparison": hyp("ask_vs_vec", "comparison", 0.025),
                         "H3 ASK beats VEC on temporal": hyp("ask_vs_vec", "temporal", 0.025),
                         "H4 ASK null accuracy above C1": hyp("ask_vs_c1", "null", 0.05)}
    # failure attribution
    for s in ("ask", "vec", "c1"):
        if s not in runs:
            continue
        per_run = []
        for run in runs[s]:
            cats = Counter(attribute(r) for r in run if not r["correct"])
            by_type = {SHORT[t]: dict(Counter(attribute(r) for r in run if not r["correct"] and r["type"] == t))
                       for t in TYPES}
            ev = [r for r in run if not r["correct"] and attribute(r) in ("wrong_abstention", "reasoning_error")]
            per_run.append({"wrong": sum(cats.values()), "categories": dict(cats), "by_type": by_type,
                            "docs_present_all_facts_present": sum(bool(r["facts_present"]) and
                                                                  all(r["facts_present"]) for r in ev),
                            "docs_present_some_fact_missing": sum(not (r["facts_present"] and
                                                                       all(r["facts_present"])) for r in ev),
                            "correct_despite_retrieval_miss": sum(
                                r["correct"] and r["type"] != "null_query"
                                and not set(r["gold_docs"]) <= set(r["context_docs"] or []) for r in run)})
        keys = sorted({k for p in per_run for k in p["categories"]})
        out["attribution"][s] = {"per_run": per_run, "mean": {k: statistics.mean(p["categories"].get(k, 0)
                                                                                  for p in per_run) for k in keys}}
    # contamination control
    if len(runs.get("cb", [])) == 3:
        cbm = [{r["id"]: r["correct"] for r in run} for run in runs["cb"]]
        cb_wrong = [i for i in ids if sum(not m[i] for m in cbm) >= 2]
        cb_right = [i for i in ids if i not in set(cb_wrong)]
        cont = {}
        for label, sub0 in (("cb_wrong", cb_wrong), ("cb_right", cb_right)):
            for name in ["all"] + ["comparison", "inference", "temporal", "null"]:
                sub = [i for i in sub0 if name == "all" or SHORT[types[i]] == name]
                if not sub:
                    continue
                a, v = mean_correct("ask", sub), mean_correct("vec", sub)
                cont[f"{label}/{name}"] = {"n": len(sub), "ask": float(a.mean()), "vec": float(v.mean()),
                                           "ask_minus_vec": float((a - v).mean()),
                                           "ci95": ci(a - v, resamples(len(sub)))}
        out["contamination"] = cont
    # predicted ranges
    for s, pr in PREDICTED.items():
        if s not in out["systems"]:
            continue
        res = {}
        for k, (lo, hi) in pr.items():
            name = "all" if k == "overall" else k
            got = out["systems"][s].get(name, {}).get("accuracy")
            if got is not None:
                res[k] = {"predicted": [lo, hi], "observed": round(100 * got, 1),
                          "inside": lo <= 100 * got <= hi}
        if s == "v02" and "ask" in out["systems"] and "v02" in out["systems"]:
            d = 100 * (out["systems"]["v02"]["all"]["accuracy"] - out["systems"]["ask"]["all"]["accuracy"])
            res["within_3_of_ask"] = {"observed_diff": round(d, 1), "inside": abs(d) <= 3}
        out["predicted"][s] = res
    path = RESULTS / "phase7_summary.json"
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"-> {path}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("dev-check")
    sub.add_parser("freeze")
    r = sub.add_parser("run")
    r.add_argument("--split", choices=["test"], required=True)
    r.add_argument("--stop-after-r1", action="store_true")
    sub.add_parser("analyze")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "dev-check":
            return dev_check()
        if a.cmd == "freeze":
            return freeze()
        if a.cmd == "run":
            return run_test(a.stop_after_r1)
        return analyze()
    except BudgetExceeded as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
