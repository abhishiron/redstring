"""Phase 2 5-article measurement: extraction tokens per article, claims per article, every rejection with its reason,
and caching/rate-limit probes. 120b only by default; --route-small runs 20b first.
Writes results/phase2_measure_5articles_<provider>_<prompt version>.json.
Run: python scripts/phase2_measure.py --provider wandb [--efforts low medium high default] [--route-small]   (provider key set)"""
import argparse
import json
import random
import time
from pathlib import Path

import openai

from redstring.chunking import chunk_text, pack, skip_reason
from redstring.data import load_multihop_corpus, load_multihop_questions, load_split
from redstring.extract import LARGE, MAX_COMPLETION, PROMPT_VERSION, SMALL, extract_pack, prompt_tokens, system_prompt
from redstring.llm import ROUTES, _client
from redstring.schema import load_schema

EFFORTS = ["low", "medium", "high", "default"]  # default = provider default effort (no reasoning_effort sent)


def pick_articles(n=5, seed=0) -> list[int]:
    """n articles that hold gold evidence for dev questions, drawn by seed."""
    docs, qs, split = load_multihop_corpus(), load_multihop_questions(), load_split()
    url = {d["url"]: i for i, d in enumerate(docs)}
    gold = sorted({url[e["url"]] for qi in split["dev"] for e in qs[qi]["evidence_list"]})
    return sorted(random.Random(seed).sample(gold, n))


def with_429_wait(fn, *a, **kw):
    for _ in range(20):
        try:
            return fn(*a, **kw)
        except openai.RateLimitError as e:
            if "tokens per day" in str(e) or "TPD" in str(e):
                raise
            time.sleep(20)  # per-minute limit: wait and retry
    raise RuntimeError("still rate limited after 20 waits")


def probe(provider: str, model: str, system: str, filler: str) -> dict:
    """Three identical raw calls with a long shared prefix: cached tokens, latency, and every rate-limit header."""
    client = _client(provider)
    msgs = [{"role": "system", "content": system + "\n\nReference text:\n" + filler},
            {"role": "user", "content": 'Reply with {"c":[]}'}]
    rows = []
    for i in range(3):
        t = time.time()
        start = time.perf_counter()
        raw = client.chat.completions.with_raw_response.create(
            model=model, messages=msgs, temperature=0, reasoning_effort="low", max_completion_tokens=64)
        r = raw.parse()
        h = raw.headers
        rows.append({"t": round(t, 2), "usage": r.usage.model_dump(), "latency_ms": round((time.perf_counter() - start) * 1000),
                     "ratelimit_headers": {k: v for k, v in h.items() if "ratelimit" in k.lower() or k.lower() == "retry-after"},
                     "limit_tokens_per_min": h.get("x-ratelimit-limit-tokens"),
                     "remaining_tokens_per_min": h.get("x-ratelimit-remaining-tokens"),
                     "limit_requests_per_day": h.get("x-ratelimit-limit-requests"),
                     "remaining_requests_per_day": h.get("x-ratelimit-remaining-requests")})
        time.sleep(1)
    return {"model": model, "calls": rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="groq", choices=["groq", "wandb"])
    ap.add_argument("--efforts", nargs="+", default=["medium"], choices=EFFORTS)
    ap.add_argument("--route-small", action="store_true", help="20b first, 120b on failure (off by default)")
    ap.add_argument("--two-pass", action="store_true", help="entity list first, then exhaustive extraction")
    args = ap.parse_args()
    out_path = Path(f"results/phase2_measure_5articles_{args.provider}_{PROMPT_VERSION}"
                    f"{'_2pass' if args.two_pass else ''}.json")
    route = {task: next(m for p, m in ROUTES[task] if p == args.provider) for task in (SMALL, LARGE)}
    tasks = (SMALL, LARGE) if args.route_small else (LARGE,)
    configs = [None if e == "default" else e for e in args.efforts]
    docs = load_multihop_corpus()
    ids = pick_articles()
    texts = {str(i): docs[i]["body"] for i in ids}
    meta = {str(i): {"source": docs[i]["source"], "published": docs[i]["published_at"][:10]} for i in ids}
    schema = load_schema("news")
    packs = {}
    for i in ids:
        chunks = chunk_text(str(i), docs[i]["body"])
        packs[str(i)] = pack([c for c in chunks if skip_reason(c["text"]) is None])
    result = {"provider": args.provider, "models": {t: route[t] for t in tasks}, "prompt_version": PROMPT_VERSION,
              "two_pass": args.two_pass,
              "prompt_tokens": prompt_tokens(schema), "articles": [{"id": i, "title": docs[i]["title"], "source": docs[i]["source"],
                            "published": docs[i]["published_at"][:10], "packs": len(packs[str(i)])} for i in ids],
              "runs": {}, "probes": []}

    filler = docs[ids[0]]["body"][:12000]
    for task in tasks:
        result["probes"].append(with_429_wait(probe, args.provider, route[task], system_prompt(schema), filler))

    for effort in configs:
        params = {"temperature": 0, "max_completion_tokens": MAX_COMPLETION,
                  **({"reasoning_effort": effort} if effort else {})}
        name = f"{'>'.join(route[t] for t in tasks)}|{effort or 'default'}"
        rows, empty_streak = [], 0
        for i in ids:
            for k, p in enumerate(packs[str(i)]):
                if empty_streak >= 2:  # reasoning ran to the cap twice in a row with no text: stop burning quota
                    break
                out = with_429_wait(extract_pack, p, texts, meta, schema, tasks=tasks, params=params,
                                    provider=args.provider, two_pass=args.two_pass)
                rows.append({"article": i, "pack": k, "failed": out["failed"], "calls": out["calls"],
                             "claims": [c.model_dump() for c in out["claims"]],
                             "rejected": out["rejected"]})  # {reason, item}: every rejection kept for review
                capped = out["failed"] and all((c["usage"] or {}).get("completion_tokens") == MAX_COMPLETION
                                               for c in out["calls"])
                empty_streak = empty_streak + 1 if capped else 0
                print(name, i, k, [(c["json_ok"], c["n_items"], c["n_kept"]) for c in out["calls"]], flush=True)
        result["runs"][name] = rows
        result.setdefault("stopped_early", {})[name] = empty_streak >= 2
        out_path.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote", out_path)


if __name__ == "__main__":
    main()
