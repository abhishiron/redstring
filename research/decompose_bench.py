"""Phase 3 step 6: LLM question decomposition for retrieval (benchmark commands; the decomposer is redstring.decompose).

One extra call per question (W&B gpt-oss-120b, temperature 0, reasoning low, JSON, cached) returns 1-3 sub-queries,
each with its entities, source names and dates labelled publish / content. Each sub-query is retrieved with a base
retriever (entity_retrieval.Config) on its own share of the 2,000-token budget; leftover budget is filled with
vector results for the whole question.

python -m research.decompose_bench --check 20      print parses of the first 20 tuning questions (makes the calls)
python -m research.decompose_bench --tune          tune on the tuning set -> results/phase3_decomp_tuning.json
python -m research.decompose_bench --final         run once on the 150 -> results/phase3_decomp_final.json (v1 prompt)
python -m research.decompose_bench --final --prompt v2   -> results/phase3_decomp_v2_final.json
python -m research.decompose_bench --leaks         sub-query entities not in the question, v1 vs v2, on the frozen 200
"""
import argparse
import itertools
import json
import os
from dataclasses import asdict

import numpy as np

from redstring import retrieval
from redstring.answer import PRICE, pack
from redstring.decompose import MODEL, PROMPTS, SYSTEM_V1, decompose, leaked_entities
from redstring.llm import sha256
from redstring.retrieval import parse_sources, publish_windows
from research.entity_retrieval import (DECOMP_FILE, RESULTS_DIR, TWOSTAGE_FILE, Config, Retriever, final_check,
                                       link_entities, norm, packed, setup, tune_grid, tuned_config, tuning_ids)
from research.evaluate import sample_dev

def to_parsed(sub: dict, retr: Retriever) -> dict:
    """A sub-query as the `parsed` dict the retrievers take, plus what could not be mapped."""
    ents, unlinked = [], []
    for e in sub.get("entities") or []:
        got = link_entities(str(e), retr.names, retr.name_set)
        if not got and norm(str(e)) in retr.name_set:  # all-lowercase names ("eBay" written "ebay")
            got = [{"span": str(e), "entity": norm(str(e)), "score": 100}]
        ents += got
        unlinked += [] if got else [str(e)]
    srcs, unmapped = set(), []
    for s in sub.get("sources") or []:
        found = parse_sources(str(s), retr.src_alias)[0]
        srcs |= found
        unmapped += [] if found else [str(s)]
    wins, bad_dates = publish_windows(sub.get("dates"))
    return {"entities": ents, "sources": srcs, "dates": wins, "publish_dates": wins,
            "unlinked_entities": unlinked, "unmapped_sources": unmapped, "bad_dates": bad_dates}


def merged_ranking(query: str, subs: list | None, retr: Retriever, cfg: Config) -> list[int]:
    """Chunk ids: retrieval.merged_ranking with `cfg` as the base retriever of each sub-query. No usable parse = the
    base retriever on the question alone."""
    sims_q = retr.sims(query)
    by_vec = [int(i) for i in np.argsort(-sims_q)]
    if not subs:
        return retr.ranked(retr.parse(query), sims_q, by_vec, cfg)["main"]
    return retrieval.merged_ranking(
        subs, by_vec, lambda sub: retr.ranked(to_parsed(sub, retr), retr.sims(str(sub["query"])), None, cfg)["main"],
        retr.chunks, pack=pack)


class DecompRetriever:
    """evaluate.py interface: search(query, k) -> chunk dicts; last_usage = the decomposition call's usage."""

    def __init__(self, retr: Retriever, provider: str | None = None, prompt: str = "v1"):
        self.retr, self.provider, self.prompt = retr, provider or "wandb", prompt
        self.config, self.last_usage = retr.config, None

    def describe(self) -> dict:
        version, system = PROMPTS[self.prompt]
        return {"strategy": f"decomp + {self.config.label()}", "config": asdict(self.config),
                "decompose_prompt_version": version, "decompose_prompt_sha256": sha256(system),
                "decompose_model": MODEL, "budget_split": "even across sub-queries, vector fill"}

    def search(self, query: str, k: int) -> list[dict]:
        d = decompose(query, self.provider, self.prompt)
        self.last_usage = d["usage"]
        ids = merged_ranking(query, d["subs"], self.retr, self.config)[:k]
        return [self.retr.chunks[ci] for ci in ids]


# Tuning grid: which base retriever serves the sub-queries. Step 5's two-stage winner did not beat the hybrid on
# the 150, so the base is chosen here, on the tuning set, among the three.
def base_configs() -> dict[str, Config]:
    return {"decomp_hybrid": Config(), "decomp_meta": Config(mode="meta"), "decomp_twostage": tuned_config(TWOSTAGE_FILE)}


def decomp_rows(provider: str, prompt: str = "v1"):
    """rows_fn for tune_grid / final_check: step 1 strategies plus each decomposition config."""
    from research.entity_retrieval import evaluate_rows, hits_at, score, HITS_KS
    from research.evaluate import TOKENIZERS

    def rows_fn(ids, questions, retr, url_to_doc, grid):
        rows = evaluate_rows(ids, questions, retr, url_to_doc)
        count = TOKENIZERS["o200k_base"]
        for row in rows:
            q = questions[row["id"]]
            d = decompose(q["query"], provider, prompt)
            row["decomposition"] = {"subs": d["subs"], "usage": d["usage"], "parse_ok": d["subs"] is not None,
                                    "leaked_entities": [leaked_entities(s, q["query"]) for s in d["subs"] or []]}
            if d["subs"]:
                maps = [to_parsed(s, retr) for s in d["subs"]]
                row["decomposition"]["mapped"] = [{"entities": [e["entity"] for e in m["entities"]],
                                                   "sources": sorted(m["sources"]), "dates": [[str(a), str(b)] for a, b in m["dates"]],
                                                   "unlinked_entities": m["unlinked_entities"],
                                                   "unmapped_sources": m["unmapped_sources"], "bad_dates": m["bad_dates"]}
                                                  for m in maps]
            for label, cfg in grid.items():
                r = merged_ranking(q["query"], d["subs"], retr, cfg)
                ctx_ids, tok = packed(r, retr.chunks, count)
                row["strategies"][label] = {**score(q, ctx_ids, retr.chunks, url_to_doc), "tokens": tok,
                                            "n_chunks": len(ctx_ids), "candidates": len(r),
                                            "docs": sorted({retr.chunks[ci]["doc_id"] for ci in ctx_ids}),
                                            **{f"hits@{k}": hits_at(q, r, retr.chunks, k) for k in HITS_KS}}
        return rows
    return rows_fn


def cost_summary(rows: list[dict]) -> dict:
    us = [r["decomposition"]["usage"] for r in rows if r["decomposition"]["usage"]]
    p, c = sum(u["prompt_tokens"] for u in us), sum(u["completion_tokens"] for u in us)
    pin, pout = PRICE[MODEL]
    return {"calls": len(us), "prompt_tokens": p, "completion_tokens": c,
            "usd": round((p * pin + c * pout) / 1e6, 4), "usd_per_question": round((p * pin + c * pout) / 1e6 / len(us), 6),
            "parse_failures": sum(not r["decomposition"]["parse_ok"] for r in rows),
            "sub_queries": {n: sum(len(r["decomposition"]["subs"] or []) == n for r in rows) for n in (0, 1, 2, 3)},
            "flagged_sub_queries": sum(bool(x) for r in rows for x in r["decomposition"].get("leaked_entities", []))}


def leaks(provider: str):
    """Flagged sub-queries (an entity not in the question) for the v1 and v2 prompts on the frozen 200."""
    questions, _, _ = setup()
    ids = sample_dev(questions, 50)  # the frozen 200, null questions included
    out = {"split": "dev", "n": len(ids), "check": leaked_entities.__doc__.strip(), "prompts": {}}
    for prompt in PROMPTS:
        per_q = {}
        for i in ids:
            q = questions[i]
            d = decompose(q["query"], provider, prompt)
            per_q[i] = {"type": q["question_type"], "subs": d["subs"],
                        "leaked": [leaked_entities(s, q["query"]) for s in d["subs"] or []]}
        subs = [x for r in per_q.values() for x in r["leaked"]]
        out["prompts"][prompt] = {
            "prompt_version": PROMPTS[prompt][0], "prompt_sha256": sha256(PROMPTS[prompt][1]),
            "sub_queries": len(subs), "flagged_sub_queries": sum(map(bool, subs)),
            "flagged_entities": sum(map(len, subs)), "questions_flagged": sum(any(r["leaked"]) for r in per_q.values()),
            "parse_failures": sum(r["subs"] is None for r in per_q.values()),
            "by_type": {t: sum(any(r["leaked"]) for r in per_q.values() if r["type"] == t)
                        for t in sorted({r["type"] for r in per_q.values()})},
            "rows": per_q}
        x = out["prompts"][prompt]
        print(prompt, {k: x[k] for k in ("sub_queries", "flagged_sub_queries", "flagged_entities", "questions_flagged",
                                         "parse_failures", "by_type")})
    (RESULTS_DIR / "phase3_decomp_leaks.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    return out


def check(n: int, provider: str, prompt: str = "v1"):
    """Print the parses of n tuning questions (question types in turn) next to the gold sources and publish dates."""
    questions, url_to_doc, retr = setup()
    ids = tuning_ids(questions)
    by_t = [[i for i in ids if questions[i]["question_type"] == t] for t in sorted({questions[i]["question_type"] for i in ids})]
    for i in [x for grp in itertools.zip_longest(*by_t) for x in grp if x is not None][:n]:  # types in turn
        q = questions[i]
        d = decompose(q["query"], provider, prompt)
        print(f"\n#{i} [{q['question_type']}] {q['query']}")
        print("  gold:", sorted({(e["source"], e["published_at"][:10]) for e in q["evidence_list"]}))
        if not d["subs"]:
            print("  UNPARSED:", (d["text"] or "")[:300])
            continue
        for s in d["subs"]:
            m = to_parsed(s, retr)
            print(f"  - {s.get('query')!r}\n    entities {s.get('entities')} -> {[e['entity'] for e in m['entities']]}"
                  f" (unlinked {m['unlinked_entities']})\n    sources {s.get('sources')} -> {sorted(m['sources'])}"
                  f"\n    dates {s.get('dates')} -> {[[str(a), str(b)] for a, b in m['dates']]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", type=int, default=0)
    ap.add_argument("--tune", action="store_true")
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--leaks", action="store_true")
    ap.add_argument("--prompt", choices=list(PROMPTS), default="v1")
    ap.add_argument("--provider", default=os.environ.get("REDSTRING_PROVIDER") or "wandb")
    a = ap.parse_args()
    if a.check:
        return check(a.check, a.provider, a.prompt)
    if a.leaks:
        return leaks(a.provider)
    if a.tune:
        out = tune_grid(base_configs(), DECOMP_FILE, decomp_rows(a.provider, "v1"),
                        note="decomposition: base retriever per sub-query; budget split evenly; vector fill")
        out["decompose_cost"] = cost_summary(out["rows"])
        out["llm_calls"] = out["decompose_cost"]["calls"]
        out["decompose_prompt_version"], out["decompose_prompt_sha256"] = PROMPTS["v1"][0], sha256(SYSTEM_V1)
        DECOMP_FILE.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
        print(json.dumps(out["decompose_cost"]))
    if a.final:
        cfg = tuned_config(DECOMP_FILE)
        path = RESULTS_DIR / ("phase3_decomp_final.json" if a.prompt == "v1" else f"phase3_decomp_{a.prompt}_final.json")
        out = final_check({"decomp": cfg}, path, decomp_rows(a.provider, a.prompt),
                          extra={"label": f"decomp + {cfg.label()}", "decompose_prompt_version": PROMPTS[a.prompt][0],
                                 "decompose_prompt_sha256": sha256(PROMPTS[a.prompt][1])})
        out["decompose_cost"] = cost_summary(out["rows"])
        out["llm_calls"] = out["decompose_cost"]["calls"]
        path.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
        print(json.dumps(out["decompose_cost"]))


if __name__ == "__main__":
    main()
