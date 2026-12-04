"""Phase 2 close: extract all 609 MultiHop-RAG articles with the final news config. Packs run in parallel; every
response is cached, so a rerun after a crash costs nothing for finished packs.
Writes results/phase2_claims_all_<provider>_<prompt version>.json: meta (config, tokens, cost), one row per pack
(article, pack, failed, calls), kept claims and rejections.
python scripts/phase2_extract_all.py --provider wandb [--two-pass] [--workers 4]"""
import argparse
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import openai

from redstring.chunking import chunk_text, pack, skip_reason
from redstring.data import load_multihop_corpus
from redstring.extract import PARAMS, PROMPT_VERSION, extract_pack, prompt_tokens
from redstring.schema import load_schema

PRICE = {"openai/gpt-oss-20b": (0.05, 0.20), "openai/gpt-oss-120b": (0.15, 0.60)}  # W&B USD / 1M tokens, 2026-12-04


def with_429_wait(fn, *a, **kw):
    for _ in range(30):
        try:
            return fn(*a, **kw)
        except openai.RateLimitError:  # W&B: "Concurrency limit reached"
            time.sleep(10)
    raise RuntimeError("still rate limited after 30 waits")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="wandb", choices=["groq", "wandb"])
    ap.add_argument("--two-pass", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    docs, schema = load_multihop_corpus(), load_schema("news")
    texts = {str(i): d["body"] for i, d in enumerate(docs)}
    meta = {str(i): {"source": d["source"], "published": d["published_at"][:10]} for i, d in enumerate(docs)}
    jobs = [(i, k, p) for i, d in enumerate(docs)
            for k, p in enumerate(pack([c for c in chunk_text(str(i), d["body"]) if skip_reason(c["text"]) is None]))]
    print(f"{len(docs)} articles, {len(jobs)} packs", flush=True)
    done = Counter()

    def run(job):
        i, k, p = job
        out = with_429_wait(extract_pack, p, texts, meta, schema, provider=args.provider, two_pass=args.two_pass)
        done["n"] += 1
        if done["n"] % 25 == 0:
            print(f"{done['n']}/{len(jobs)} packs", flush=True)
        return {"article": i, "pack": k, "failed": out["failed"], "calls": out["calls"],
                "claims": [c.model_dump() for c in out["claims"]], "rejected": out["rejected"]}

    with ThreadPoolExecutor(args.workers) as pool:
        rows = list(pool.map(run, jobs))
    calls = [c for r in rows for c in r["calls"]]
    prompt = sum((c["usage"] or {}).get("prompt_tokens", 0) for c in calls)
    completion = sum((c["usage"] or {}).get("completion_tokens", 0) for c in calls)
    cost = sum(((c["usage"] or {}).get("prompt_tokens", 0) * PRICE[c["model"]][0]
                + (c["usage"] or {}).get("completion_tokens", 0) * PRICE[c["model"]][1]) / 1e6 for c in calls)
    kept = sum(len(r["claims"]) for r in rows)
    rejected = Counter(x["reason"] for r in rows for x in r["rejected"])
    meta_out = {"provider": args.provider, "model": next(c["model"] for c in calls), "prompt_version": PROMPT_VERSION,
                "params": PARAMS, "two_pass": args.two_pass, "prompt_tokens": prompt_tokens(schema),
                "articles": len(docs), "packs": len(rows), "failed_packs": sum(r["failed"] for r in rows),
                "claims_kept": kept, "claims_rejected": sum(rejected.values()),
                "rejections": dict(rejected.most_common()), "tokens": {"prompt": prompt, "completion": completion},
                "cost_usd": cost, "cached_calls": sum(c["cached"] for c in calls), "calls": len(calls)}
    out = Path(f"results/phase2_claims_all_{args.provider}_{PROMPT_VERSION}{'_2pass' if args.two_pass else ''}.json")
    out.write_text(json.dumps({"meta": meta_out, "rows": rows}, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in meta_out.items() if k != "rejections"}, indent=1))
    print("rejections", dict(rejected.most_common(12)))
    print("wrote", out)


if __name__ == "__main__":
    main()
