"""Re-DocRED evaluation of the extractor on 50 fixed documents (redocred.eval_docs: seed 0, dev split for tuning,
test split once at the end), one document per call (two calls with --two-pass).
Micro P/R/F1 overall and on evidence-backed gold labels only, top relations by gold count, recall split by gold
evidence (one sentence vs several), precision split by the claim's own evidence, cost and tokens per document;
every claim, rejection and call saved for error analysis.
python scripts/redocred_eval.py --provider wandb --split dev [--two-pass] [--effort medium] [--tag r1]"""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from pathlib import Path

import openai

from redstring.chunking import chunk_text, pack
from redstring.data import load_redocred
from redstring.extract import PARAMS, PROMPT_VERSION, extract_pack, prompt_tokens
from redstring.grounding import sentence_spans
from redstring.llm import ROUTES
from redstring.redocred import doc_text, eval_docs, gold_set, resolve, score, triples_from_claims
from redstring.schema import load_schema

PRICE = {"openai/gpt-oss-20b": (0.05, 0.20), "openai/gpt-oss-120b": (0.15, 0.60)}  # W&B USD / 1M tokens, 2026-12-04
DOMAIN = "Wikipedia articles"
MAX_COMPLETION = 16000  # a document has ~33 gold relations; 6,000 (the news cap) could cut the reply short


def evidence_kind(n_sents: int) -> str:
    return {0: "no evidence", 1: "one sentence"}.get(n_sents, "several sentences")


def with_429_wait(fn, *a, **kw):
    """W&B answers 429 "Concurrency limit reached" when too many calls are in flight: wait and retry."""
    for _ in range(30):
        try:
            return fn(*a, **kw)
        except openai.RateLimitError:
            time.sleep(10)
    raise RuntimeError("still rate limited after 30 waits")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="wandb", choices=["groq", "wandb"])
    ap.add_argument("--effort", default=PARAMS["reasoning_effort"], choices=["low", "medium", "high"])
    ap.add_argument("--docs", type=int, default=50, help="first N of the 50 (smoke test)")
    ap.add_argument("--split", default="dev", choices=["dev", "test"], help="dev for tuning; test once at the end")
    ap.add_argument("--two-pass", action="store_true", help="pass 1 lists entities, pass 2 extracts exhaustively")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--tag", default="", help="tuning round label, part of the output name")
    args = ap.parse_args()
    schema, docs = load_schema("redocred"), eval_docs(load_redocred(args.split))[:args.docs]
    params = {**PARAMS, "reasoning_effort": args.effort, "max_completion_tokens": MAX_COMPLETION}
    claims, rejected, calls, failed = [], [], [], []

    def run(d):
        text = doc_text(d)
        (p,) = pack(chunk_text(d["title"], text), budget=10**6)  # the whole document in one call
        return with_429_wait(extract_pack, p, {d["title"]: text}, {}, schema, params=params, domain=DOMAIN,
                             provider=args.provider, two_pass=args.two_pass)

    with ThreadPoolExecutor(args.workers) as pool:
        outs = list(pool.map(run, docs))
    for n, (d, out) in enumerate(zip(docs, outs), 1):
        claims += out["claims"]
        rejected += [{"title": d["title"], **r} for r in out["rejected"]]
        calls += [{"title": d["title"], **c} for c in out["calls"]]
        if out["failed"]:
            failed.append(d["title"])
        print(f"{n}/{len(docs)} {d['title'][:40]!r}: {len(out['claims'])} kept, {len(out['rejected'])} rejected, "
              f"failed={out['failed']}", flush=True)

    preds = triples_from_claims(claims, schema)
    keys = resolve(docs, preds)
    gold, s = gold_set(docs), score(docs, preds)
    s_ev = score(docs, preds, evidence_only=True)
    tp = {k for k in keys if k is not None} & gold
    # recall by the gold label's evidence sentences; precision by the claim's own evidence (sentences it cites)
    gold_kind = {(d["title"], lab["r"], lab["h"], lab["t"]): evidence_kind(len(set(lab["evidence"])))
                 for d in docs for lab in d["labels"]}
    recall_split = {k: {"gold": sum(v == k for v in gold_kind.values()),
                        "tp": sum(gold_kind[g] == k for g in tp)} for k in set(gold_kind.values())}
    claim_kind = [evidence_kind(len(sentence_spans(c.evidence.text))) for c in claims]
    prec_split = {}
    for kind in ("one sentence", "several sentences"):
        ks = {k for k, ck in zip(keys, claim_kind) if ck == kind and k is not None}
        prec_split[kind] = {"pred": len(ks), "tp": len(ks & gold)}
    name_of = {r.id: k for k, r in schema.relations.items()}
    usage = [c["usage"] or {} for c in calls]
    model = next(c["model"] for c in calls if c["task"] != "entities")
    prompt = sum(u.get("prompt_tokens", 0) for u in usage)
    completion = sum(u.get("completion_tokens", 0) for u in usage)
    cost = (prompt * PRICE[model][0] + completion * PRICE[model][1]) / 1e6
    meta = {"provider": args.provider, "model": model, "route": ROUTES["extract"], "effort": args.effort,
            "split": args.split, "two_pass": args.two_pass, "tag": args.tag,
            "prompt_version": PROMPT_VERSION, "prompt_tokens": prompt_tokens(schema, DOMAIN), "docs": len(docs),
            "max_completion_tokens": MAX_COMPLETION, "temperature": params["temperature"],
            "relations": s["relations"], "macro_f1": s["macro_f1"], "entities": s["entities"],
            "relations_evidence_backed": s_ev["relations"],
            "asserted_only": score(docs, triples_from_claims([c for c in claims if c.is_edge], schema))["relations"],
            "recall_by_gold_evidence": recall_split, "precision_by_claim_evidence": prec_split,
            "tokens": {"prompt": prompt, "completion": completion, "per_doc": (prompt + completion) / len(docs),
                       "completion_per_doc": completion / len(docs)},
            "cost_usd": cost, "failed_docs": failed,
            "rejections": dict(Counter(r["reason"] for r in rejected).most_common())}
    top = sorted(s["per_relation"].items(), key=lambda kv: -kv[1]["gold"])[:10]
    name = "_".join(x for x in (f"redocred_{args.split}{len(docs)}", args.provider, PROMPT_VERSION, args.effort,
                                "2pass" if args.two_pass else "", args.tag) if x)
    out = Path(f"results/{name}.json")
    out.write_text(json.dumps({"meta": meta, "top_relations": {f"{r} {name_of.get(r, '?')}": v for r, v in top},
                               "per_relation": s["per_relation"],
                               "claims": [{**c.model_dump(), "resolved": k, "correct": k in gold}
                                          for c, k in zip(claims, keys)],
                               "rejected": rejected, "calls": calls}, indent=1, ensure_ascii=False), encoding="utf-8")
    r = s["relations"]
    print(f"\nmicro P {r['precision']:.3f} R {r['recall']:.3f} F1 {r['f1']:.3f} (tp {r['tp']}, pred {r['pred']}, "
          f"gold {r['gold']}); macro F1 {s['macro_f1']:.3f}; asserted-only F1 {meta['asserted_only']['f1']:.3f}")
    e = s_ev["relations"]
    print(f"evidence-backed P {e['precision']:.3f} R {e['recall']:.3f} F1 {e['f1']:.3f} (tp {e['tp']}, "
          f"pred {e['pred']}, gold {e['gold']})")
    for k, v in top:
        print(f"  {k} {name_of.get(k, '?'):<45} gold {v['gold']:>4} pred {v['pred']:>4} P {v['precision']:.2f} "
              f"R {v['recall']:.2f} F1 {v['f1']:.2f}")
    print("recall by gold evidence:", {k: f"{v['tp']}/{v['gold']} = {v['tp'] / max(v['gold'], 1):.3f}"
                                       for k, v in recall_split.items()})
    print("precision by claim evidence:", {k: f"{v['tp']}/{v['pred']} = {v['tp'] / max(v['pred'], 1):.3f}"
                                           for k, v in prec_split.items()})
    print(f"tokens {prompt:,} + {completion:,} ({meta['tokens']['per_doc']:.0f}/doc, completion "
          f"{meta['tokens']['completion_per_doc']:.0f}/doc); cost ${cost:.4f}; rejections {meta['rejections']}")
    print("wrote", out)


if __name__ == "__main__":
    main()
