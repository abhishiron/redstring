"""v0.5.0 evaluation runner (docs/v0.5.0_design.md D; approved 2026-12-24). Dev split and the non-news set only;
the MultiHop-RAG test split is never loaded (only its ids, to assert there is no overlap).

python -m research.v050_eval estimate                 cost estimate, no call
python -m research.v050_eval run [--accept-projection]   the run: 767 dev x 6 systems, then 12 non-news x 6
python -m research.v050_eval analyze                  every D3 / D4 number from the result files, no call

Before any call: the pinned host (Phase 7's: HF router, openai/gpt-oss-120b:amazon-bedrock), the dev counts, and the
non-news question file committed with its SHA-256 in the design document. During the run: spend counted at
$0.20 / $0.80 per M tokens, stop below the $4 cap; projection after VEC, stop above $3.50 unless accepted; stop if
a hybrid or BM25 ranking ever falls back to vector search or the backend model changes. Every reply cached in
.redstring/cache_v050; rows appended to results/v050/<split>_<system>.jsonl as they finish, so an interrupted run
resumes where it stopped (rows with an error are retried).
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

import numpy as np

from research.phase7 import BASE_URL, MODEL, PROVIDER, ci, mcnemar, resamples, squash, with_retries

SYSTEMS = ["vec", "bm25", "hyb", "hybs", "ask1", "askh"]
NO_PLAN = {"vec", "bm25", "hyb", "hybs"}
PROFILE = {"ask1": "v0.1", "askh": "v0.5"}
WANT_RETRIEVAL = {"vec": "vector", "bm25": "keyword", "hyb": "hybrid", "hybs": "hybrid", "ask1": "vector",
                  "askh": "hybrid"}
DEV_COUNTS = {"comparison_query": 257, "inference_query": 245, "temporal_query": 175, "null_query": 90}
K, BUDGET, WORKERS = 60, 2000, 8
LIST_PRICE, COUNT_PRICE = (0.15, 0.60), (0.20, 0.80)
CAP_USD, PROJECTION_STOP_USD = 4.0, 3.50
RESERVE_USD = 0.05  # 8 questions in flight x at most ~$0.005 each (two calls): stop before a call could pass the cap
EST_LIST = {"vec": 0.00035, "bm25": 0.00035, "hyb": 0.00035, "hybs": 0.00035, "ask1": 0.00064, "askh": 0.00035}
N_DEV, N_NONNEWS = 767, 12
OUT, CACHE = Path("results/v050"), Path(".redstring/cache_v050")
_lock = threading.RLock()


class Stop(Exception):
    """Stops the whole run (never recorded as a per-question error)."""


class BudgetExceeded(Stop):
    pass


class FallbackStop(Stop):
    pass


class HostChanged(Stop):
    pass


class ProjectionStop(Stop):
    pass


# ---------- checks before any call ----------

def check_host(env=os.environ) -> None:
    if env.get("REDSTRING_BASE_URL") != BASE_URL:
        raise SystemExit(f"REDSTRING_BASE_URL must be {BASE_URL} (the pinned host); run scripts/load_env.ps1")
    if env.get("REDSTRING_TRACING"):
        raise SystemExit("REDSTRING_TRACING is set: the evaluation runs untraced")


def check_dev(ids: list[int], types: list[str], test_ids: list[int]) -> None:
    if len(ids) != N_DEV or len(set(ids)) != N_DEV or dict(Counter(types)) != DEV_COUNTS:
        raise SystemExit(f"dev split: {len(ids)} ids, types {dict(Counter(types))}; expected {N_DEV}, {DEV_COUNTS}")
    if set(ids) & set(test_ids):
        raise SystemExit("a test-split id is in the question list; stopped before any call")


# ---------- spend ----------

class Spend:
    def __init__(self, path: Path, cap: float = CAP_USD):
        self.path, self.cap = path, cap
        self.data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
            "counted_usd": 0.0, "by_stage": {}, "new_questions": {}, "backend_model": None}

    @property
    def counted(self) -> float:
        return self.data["counted_usd"]

    def check(self) -> None:
        if self.counted + RESERVE_USD >= self.cap:
            raise BudgetExceeded(f"spend cap ${self.cap} (counted ${self.counted:.4f} + ${RESERVE_USD} reserve); "
                                 "stopped")

    def add(self, stage: str, prompt_tokens: int, completion_tokens: int) -> None:
        usd = (prompt_tokens * COUNT_PRICE[0] + completion_tokens * COUNT_PRICE[1]) / 1e6
        with _lock:
            self.data["counted_usd"] += usd
            self.data["by_stage"][stage] = self.data["by_stage"].get(stage, 0.0) + usd
            self.data["new_questions"][stage] = self.data["new_questions"].get(stage, 0) + 1

    def backend(self, model: str | None) -> None:
        """One backend model for the whole run (Phase 7 host rule 4)."""
        if not model:
            return
        with _lock:
            if self.data["backend_model"] is None:
                self.data["backend_model"] = model
            elif model != self.data["backend_model"]:
                raise HostChanged(f"backend model changed: {self.data['backend_model']} -> {model}")

    def save(self) -> None:
        with _lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=1), encoding="utf-8")


def estimate(n_dev: int = N_DEV, n_nonnews: int = N_NONNEWS) -> dict:
    """List-price and counted estimate before the run (design D5)."""
    per = {s: round(EST_LIST[s] * (n_dev + n_nonnews), 4) for s in SYSTEMS}
    total = sum(per.values())
    return {"per_system_list_usd": per, "list_usd": round(total, 2),
            "counted_usd": round(total * COUNT_PRICE[0] / LIST_PRICE[0], 2), "cap_usd": CAP_USD}


def projection(spend: Spend, vec_stage: str, remaining: dict[str, int]) -> float:
    """Counted spend so far + the remaining questions' estimates, scaled by VEC's observed cost per new question."""
    n_new = spend.data["new_questions"].get(vec_stage, 0)
    est_counted = EST_LIST["vec"] * COUNT_PRICE[0] / LIST_PRICE[0]
    ratio = (spend.data["by_stage"].get(vec_stage, 0.0) / n_new / est_counted) if n_new else 1.0
    return spend.counted + ratio * sum(EST_LIST[s] * COUNT_PRICE[0] / LIST_PRICE[0] * n for s, n in remaining.items())


def check_projection(value: float, accepted: bool) -> None:
    if value > PROJECTION_STOP_USD and not accepted:
        raise ProjectionStop(f"projected counted spend ${value:.2f} > ${PROJECTION_STOP_USD}: stopped for the owner "
                             f"(rerun with --accept-projection to go on; the cap stays ${CAP_USD})")


# ---------- one question ----------

# ask1 / askh: Answer.model is the requested name; the server's name is in each llm.complete reply (plan and answer).
# Fix of 2026-12-24 (design G, after VEC, BM25, HYB, HYBS had finished): record every reply of one ask per thread.
_replies = threading.local()


def _record_replies() -> None:
    from redstring import ask, decompose
    with _lock:
        for mod in (ask, decompose):
            if not getattr(mod.complete, "v050_recorded", False):
                def recorded(*a, _fn=mod.complete, **kw):
                    r = _fn(*a, **kw)
                    if getattr(_replies, "log", None) is not None:
                        _replies.log.append(r)
                    return r
                recorded.v050_recorded = True
                mod.complete = recorded


def reply_model(replies: list[dict]) -> str:
    """The one model name the server's replies give (cached replies included); stops on none or on two."""
    names = {r.get("backend_model") for r in replies}
    if not replies or None in names or "" in names:
        raise HostChanged(f"a reply has no model name: {sorted(map(str, names))}")
    if len(names) > 1:
        raise HostChanged(f"backend model changed within one question: {sorted(names)}")
    return names.pop()


def answer_one(rs, system: str, query: str, cache_dir: Path) -> dict:
    """Label-mode answer of one system: ranking (+ plan for ask1 / askh), 60 ranked chunks, 2,000-token packing,
    the baseline-v2-vector prompt. Raises FallbackStop if the ranking is not the one the system names."""
    from redstring.answer import LABEL_PROMPT_VERSION, LABEL_SYSTEM, TEMPERATURE, pack as label_pack
    from redstring.ask import _label_view
    from redstring.llm import complete
    s = rs.searcher()
    if system in NO_PLAN:
        if system != "vec" and s.keyword is None:
            raise FallbackStop(f"{system}: the index has no keyword index (would fall back to vector search)")
        order = {"vec": lambda: s.by_vec(query), "bm25": lambda: s.by_kw(query), "hyb": lambda: s.order(query, True),
                 "hybs": lambda: s.ranking(query, None, BUDGET, None, hybrid=True)}[system]()
        ranked = [s.chunks[ci] for ci in order[:K]]
        parts = label_pack([_label_view(c) for c in ranked], BUDGET)
        msgs = [{"role": "system", "content": LABEL_SYSTEM},
                {"role": "user", "content": "Context:\n" + "\n\n".join(parts) + f"\n\nQuestion: {query}"}]
        r = with_retries(complete, "answer", msgs, prompt_version=LABEL_PROMPT_VERSION, evaluation=True,
                         provider=PROVIDER, model=MODEL, cache_dir=cache_dir, reasoning_effort="low",
                         temperature=TEMPERATURE)
        u = r["usage"] or {}
        return {"text": r["text"], "cached": r["cached"], "prompt_tokens": u.get("prompt_tokens") or 0,
                "completion_tokens": u.get("completion_tokens") or 0, "calls": 1,
                "backend": r.get("backend_model") or r["model"], "parts": parts,
                "passages": [c["text"] for c in ranked[:len(parts)]], "paths": [c["path"] for c in ranked[:len(parts)]],
                "retrieval": WANT_RETRIEVAL[system], "sub_queries": None}
    rs.cache_dir = cache_dir
    _record_replies()
    _replies.log = []
    try:
        a = with_retries(rs.ask, query, style="label", provider=PROVIDER, model=MODEL, profile=PROFILE[system])
    finally:
        replies, _replies.log = _replies.log, None
    backend = reply_model(replies)
    if a.settings["retrieval_applied"] != WANT_RETRIEVAL[system]:
        raise FallbackStop(f"{system}: ranking was {a.settings['retrieval_applied']} ({a.note})")
    return {"text": a.text, "cached": a.cached,
            "prompt_tokens": sum((u or {}).get("prompt_tokens") or 0 for u in a.usage.values()),
            "completion_tokens": sum((u or {}).get("completion_tokens") or 0 for u in a.usage.values()),
            "calls": len(a.usage), "backend": backend, "parts": a.context,
            "passages": [c.text for c in a.citations], "paths": [c.path for c in a.citations],
            "retrieval": a.settings["retrieval_applied"], "sub_queries": a.sub_queries}


def score_row(item: dict, r: dict) -> dict:
    """Label correctness and the context measures: MultiHop facts (Phases 3-7 rule) or non-news quotes (D6)."""
    from redstring.answer import is_refusal, normalize, parse_answer
    from research.nonnews import quote_in_context, reached
    pred = parse_answer(r["text"])
    ok = {normalize(a) for a in [item["answer"], *item.get("accepted", [])]}
    row = {"id": item["id"], "type": item["type"], "gold": item["answer"], "raw": r["text"], "pred": pred,
           "correct": pred is not None and normalize(pred) in ok, "refused": pred is not None and is_refusal(pred),
           "retrieval": r["retrieval"], "prompt_tokens": r["prompt_tokens"],
           "completion_tokens": r["completion_tokens"], "llm_calls": r["calls"], "cached": r["cached"],
           "backend_model": r["backend"], "sub_queries": r["sub_queries"], "error": None}
    if "evidence" in item:  # MultiHop-RAG
        t = squash("\n\n".join(r["parts"]))
        row["facts_present"] = [squash(e["fact"]) in t for e in item["evidence"]]
    else:  # non-news
        row["reached"] = reached(item, r["passages"])
        row["quotes_found"] = [quote_in_context(g["quote"], r["passages"]) for g in item["gold"]]
    row["context_files"] = sorted(set(r["paths"]))
    return row


# ---------- one system ----------

def load_rows(path: Path) -> dict:
    """The latest row per question id (a retried question appends a newer row)."""
    rows = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                rows[r["id"]] = r
    return rows


def run_system(rs, system: str, items: list[dict], stage: str, spend: Spend, out: Path = OUT,
               cache_dir: Path = CACHE, workers: int = WORKERS) -> dict:
    """Every question of one system; resumes from the rows already written (errors are retried)."""
    path = out / f"{stage}.jsonl"
    done = {i for i, r in load_rows(path).items() if not r["error"]}
    todo = [it for it in items if it["id"] not in done]
    out.mkdir(parents=True, exist_ok=True)
    stop, failure, t0, n = threading.Event(), [], time.perf_counter(), [0]

    def job(item):
        if stop.is_set():
            return
        try:
            spend.check()
            w0 = time.perf_counter()
            r = answer_one(rs, system, item["query"], cache_dir)
            spend.backend(r["backend"])
            if not r["cached"]:
                spend.add(stage, r["prompt_tokens"], r["completion_tokens"])
            row = {**score_row(item, r), "wall_ms": round((time.perf_counter() - w0) * 1000)}
        except Stop as e:
            stop.set()
            failure.append(e)
            return
        except Exception as e:  # noqa: BLE001 - recorded, retried on the next session
            row = {"id": item["id"], "type": item["type"], "gold": item["answer"], "error":
                   f"{type(e).__name__}: {str(e)[:300]}"}
        except BaseException:  # interrupted: the queued questions must not go on calling
            stop.set()
            raise
        with _lock:
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            n[0] += 1
            if n[0] % 100 == 0:
                spend.save()
                print(f"  {stage}: {n[0]}/{len(todo)} ({time.perf_counter() - t0:.0f}s, counted "
                      f"${spend.counted:.3f})", file=sys.stderr, flush=True)

    try:
        with ThreadPoolExecutor(workers) as ex:
            list(ex.map(job, todo))
    finally:
        spend.save()
    if failure:
        raise failure[0]
    return load_rows(path)


# ---------- the run ----------

def dev_items() -> list[dict]:
    from research.data import load_multihop_questions, load_split
    qs, split = load_multihop_questions(), load_split()
    ids = list(split["dev"])
    check_dev(ids, [qs[i]["question_type"] for i in ids], split["test"])
    return [{"id": i, "query": qs[i]["query"], "type": qs[i]["question_type"], "answer": qs[i]["answer"],
             "evidence": [{"fact": e["fact"]} for e in qs[i]["evidence_list"]]} for i in ids]


def nonnews_items() -> list[dict]:
    from research.nonnews import QUESTIONS
    return [{"id": q["id"], "query": q["question"], "type": q["group"], "answer": q["answer"],
             "accepted": q["accepted"], "gold": q["gold"]} for q in json.loads(QUESTIONS.read_text(encoding="utf-8"))]


def run(accept_projection: bool = False) -> int:
    from redstring import Redstring
    from research.nonnews import CORPUS, frozen, require_corpus
    from research.phase4_repro import MD_DIR
    require_corpus()  # the files are not in the repository
    check_host()
    q_hash = frozen()  # before any retrieval on the non-news folder, and before any call
    dev, nn = dev_items(), nonnews_items()
    assert len(nn) == N_NONNEWS
    spend = Spend(OUT / "spend.json")
    spend.data["nonnews_questions_sha256"] = q_hash
    rs_dev = Redstring(MD_DIR)  # writable open: upgraded to schema 3 if needed
    rs_nn = Redstring(CORPUS)
    rs_nn.index()  # local, free
    for rs in (rs_dev, rs_nn):
        if not rs.store().fts:
            raise FallbackStop(f"{rs.db_path} has no keyword index")
        rs.searcher()  # built once before the worker threads
    for system in SYSTEMS:
        rows = run_system(rs_dev, system, dev, f"dev_{system}", spend)
        print(f"dev {system}: {sum(r.get('correct', False) for r in rows.values())}/{len(rows)} correct, counted "
              f"${spend.counted:.3f}", flush=True)
        if system == "vec":
            remaining = {s: N_DEV + N_NONNEWS for s in SYSTEMS[1:]} | {"vec": N_NONNEWS}
            spend.data["projection_usd"] = round(projection(spend, "dev_vec", remaining), 4)
            spend.save()
            check_projection(spend.data["projection_usd"], accept_projection)
    for system in SYSTEMS:
        run_system(rs_nn, system, nn, f"nonnews_{system}", spend)
    print(f"done: counted ${spend.counted:.3f}; python -m research.v050_eval analyze")
    return 0


# ---------- analysis ----------

def analyze(out: Path = OUT) -> dict:
    """D3 rule, D4 numbers. Rows must be complete (no errors) for the rule; otherwise reported as incomplete."""
    res: dict = {"systems": {}, "nonnews": {}, "comparisons": {}, "incomplete": []}
    dev = {s: load_rows(out / f"dev_{s}.jsonl") for s in SYSTEMS}
    nn = {s: load_rows(out / f"nonnews_{s}.jsonl") for s in SYSTEMS}
    for s in SYSTEMS:
        if len(dev[s]) != N_DEV or any(r["error"] for r in dev[s].values()):
            res["incomplete"].append(f"dev_{s}")
        if len(nn[s]) != N_NONNEWS or any(r["error"] for r in nn[s].values()):
            res["incomplete"].append(f"nonnews_{s}")
    ids = sorted(dev["ask1"]) if dev["ask1"] else []
    idx = resamples(len(ids)) if ids else None
    for s in SYSTEMS:
        rows = [dev[s].get(i) for i in ids]
        if not ids or any(r is None or r["error"] for r in rows):
            continue
        correct = np.array([r["correct"] for r in rows], dtype=float)
        ans = [r for r in rows if r["type"] != "null_query"]
        null = [r for r in rows if r["type"] == "null_query"]
        res["systems"][s] = {
            "accuracy": round(float(correct.mean()), 4), "ci95": [round(x, 4) for x in ci(correct, idx)],
            "by_type": {t: round(statistics.mean(r["correct"] for r in rows if r["type"] == t), 4) for t in DEV_COUNTS},
            "null_accuracy": round(statistics.mean(r["refused"] for r in null), 4),
            "false_refusals": round(statistics.mean(r["refused"] for r in ans), 4),
            "fact_recall": round(statistics.mean(sum(r["facts_present"]) / len(r["facts_present"]) for r in ans), 4),
            "tokens_mean": [round(statistics.mean(r["prompt_tokens"] for r in rows)),
                            round(statistics.mean(r["completion_tokens"] for r in rows))],
            "list_usd_per_question": round(statistics.mean(
                (r["prompt_tokens"] * LIST_PRICE[0] + r["completion_tokens"] * LIST_PRICE[1]) / 1e6 for r in rows), 6),
            "median_wall_ms": statistics.median(r["wall_ms"] for r in rows)}
    sysd = res["systems"]

    def col(s):
        return [dev[s][i]["correct"] for i in ids]
    for a, b in [("askh", "ask1"), ("askh", "hybs"), ("askh", "hyb")] + [(s, "ask1") for s in SYSTEMS if s != "ask1"]:
        if a in sysd and b in sysd:
            res["comparisons"][f"{a} vs {b}"] = mcnemar(col(a), col(b))
    for s in SYSTEMS:
        rows = list(nn[s].values())
        if len(rows) == N_NONNEWS and not any(r["error"] for r in rows):
            answerable = [r for r in rows if r["reached"] is not None]
            res["nonnews"][s] = {"reached": sum(r["reached"] for r in answerable), "answerable": len(answerable),
                                 "named_document_reached": sum(r["reached"] for r in answerable
                                                               if r["type"] == "named_document"),
                                 "accuracy": round(statistics.mean(r["correct"] for r in rows), 4)}
    if not res["incomplete"]:
        h, v = sysd["askh"], sysd["ask1"]
        m = res["comparisons"]["askh vs ask1"]
        rules = {
            "1_overall_better_p_lt_0.05": h["accuracy"] > v["accuracy"] and m["p"] < 0.05,
            "2_null_drop_le_5": (v["null_accuracy"] - h["null_accuracy"]) * 100 <= 5.0,
            "3_false_refusal_rise_le_2": (h["false_refusals"] - v["false_refusals"]) * 100 <= 2.0,
            "4_nonnews_reached_ge_ask1_minus_1": res["nonnews"]["askh"]["reached"]
            >= res["nonnews"]["ask1"]["reached"] - 1}
        res["default_rule"] = {"rules": rules, "passed": all(rules.values())}
    return res


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="research.v050_eval")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("estimate")
    r = sub.add_parser("run")
    r.add_argument("--accept-projection", action="store_true")
    sub.add_parser("analyze")
    a = p.parse_args(argv)
    if a.cmd == "estimate":
        print(json.dumps(estimate(), indent=1))
        return 0
    if a.cmd == "run":
        try:
            return run(a.accept_projection)
        except Stop as e:
            print(f"STOPPED: {e}", file=sys.stderr)
            return 3
    res = analyze()
    (OUT / "summary.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items()}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
