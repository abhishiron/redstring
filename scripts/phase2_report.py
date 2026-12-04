"""Summarise a phase2_measure result: tokens, claims, grounding, routing, probes, day or cost estimates.
python scripts/phase2_report.py [results/phase2_measure_5articles_wandb.json]"""
import json
import random
import sys
from collections import Counter

from redstring.chunking import n_tokens
from redstring.data import load_multihop_corpus, load_redocred
from redstring.extract import system_prompt
from redstring.redocred import doc_text, eval_docs
from redstring.schema import load_schema

TPD = 200_000  # Groq free tier, per model
CORPUS_TOKENS = 1_381_153  # all 609 article bodies, o200k_base (docs/phase2_extraction_design.md)
# W&B Inference list prices, USD per 1M tokens (input, output), wandb.ai/site/inference/openai-models, 2026-12-04
PRICE = {"openai/gpt-oss-20b": (0.05, 0.20), "openai/gpt-oss-120b": (0.15, 0.60)}
R = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "results/phase2_measure_5articles.json", encoding="utf-8"))
PAID = R.get("provider", "groq") != "groq"
docs = load_multihop_corpus()
art_ids = [a["id"] for a in R["articles"]]
body = sum(n_tokens(docs[i]["body"]) for i in art_ids)


def usage(calls):
    t = Counter()
    for c in calls:
        u = c["usage"] or {}
        t["prompt"] += u.get("prompt_tokens", 0)
        t["completion"] += u.get("completion_tokens", 0)
        t["reasoning"] += ((u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)
        t["cached"] += ((u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
        t["calls"] += 1
    t["billable"] = t["prompt"] - t["cached"] + t["completion"]  # cached tokens do not count (Groq docs)
    return t


def usd(t, model):  # full prompt price: no W&B cached-token discount is published
    pin, pout = PRICE[model]
    return (t["prompt"] * pin + t["completion"] * pout) / 1e6


def summary(rows):
    t = usage([c for r in rows for c in r["calls"]])
    items = sum(r["calls"][-1]["n_items"] for r in rows if r["calls"][-1]["json_ok"])
    kept = sum(len(r["claims"]) for r in rows)
    return t, {"packs": len(rows), "failed_packs": sum(r["failed"] for r in rows),
               "json_retries": sum(c["attempt"] > 1 for r in rows for c in r["calls"]),
               "items": items, "kept": kept, "pass_rate": kept / items if items else 0,
               "claims_per_article": kept / len(art_ids), "rejections": Counter(x for r in rows for x in r["rejected"])}


print(f"5 articles {art_ids}, body {body:,} tokens ({body / 5:.0f}/article; corpus mean 2,268)\n")
print("config | calls | input/art | cached/art | output/art (reasoning) | billable/art | claims/art | pass | failed packs")
S = {}
for name, rows in R["runs"].items():
    t, s = summary(rows)
    S[name] = (t, s)
    print(f"{name} | {t['calls']} | {t['prompt'] / 5:.0f} | {t['cached'] / 5:.0f} | {t['completion'] / 5:.0f} "
          f"({t['reasoning'] / 5:.0f}) | {t['billable'] / 5:.0f} | {s['claims_per_article']:.1f} | "
          f"{s['pass_rate']:.0%} | {s['failed_packs']}/{s['packs']} (JSON retries {s['json_retries']})")
    print("   rejections:", dict(s["rejections"].most_common(6)))

# routing: 20b low first; a pack goes to 120b low if 20b failed JSON or more than half its claims failed grounding
small, large = R["runs"]["openai/gpt-oss-20b|low"], R["runs"]["openai/gpt-oss-120b|low"]
routed = [r for r in small if r["failed"] or r["calls"][-1]["n_kept"] * 2 < r["calls"][-1]["n_items"]]
keys = {(r["article"], r["pack"]) for r in routed}
big = [r for r in large if (r["article"], r["pack"]) in keys]
ts, tl = usage([c for r in small for c in r["calls"]]), usage([c for r in big for c in r["calls"]])
claims = [c for r in small if (r["article"], r["pack"]) not in keys for c in r["claims"]] + \
         [c for r in big for c in r["claims"]]
print(f"\nROUTING (20b low, then 120b low): {len(routed)}/{len(small)} packs routed; 20b billable {ts['billable']:,}, "
      f"120b billable {tl['billable']:,}; claims {len(claims)} ({len(claims) / 5:.1f}/article)")

scale = CORPUS_TOKENS / body
if PAID:
    print(f"\nCOST ({R['provider']} list prices): this run "
          + ", ".join(f"{n} ${usd(t, n.split('|')[0]):.4f}" for n, (t, _) in S.items()))
    c20, c120 = usd(ts, "openai/gpt-oss-20b") * scale, usd(tl, "openai/gpt-oss-120b") * scale
    print(f"  all 609 articles routed: 20b ${c20:.2f} + 120b ${c120:.2f} = ${c20 + c120:.2f}")
print("\nESTIMATE all 609 articles (scaled by body tokens x%.1f), if on Groq free tier, 200K/day per model:" % scale)
for name, (t, _) in S.items():
    print(f"  {name} alone: {t['billable'] * scale:,.0f} tokens -> {t['billable'] * scale / TPD:.1f} days")
d20, d120 = ts["billable"] * scale / TPD, tl["billable"] * scale / TPD
print(f"  routed: 20b {ts['billable'] * scale:,.0f} ({d20:.1f} d) + 120b {tl['billable'] * scale:,.0f} ({d120:.1f} d) "
      f"in parallel -> {max(d20, d120):.1f} days")

rd = eval_docs(load_redocred("test"))
rsys = n_tokens(system_prompt(load_schema("redocred"), "Wikipedia articles"))
rin = sum(rsys + n_tokens(doc_text(d)) + 10 for d in rd)
gold = sum(len(d["labels"]) for d in rd)
print(f"\nRE-DOCRED 50 test docs (seed 0): {gold} gold labels, input {rin:,} at 1 doc/call (prompt {rsys})")
for name, (t, s) in S.items():
    if "low" not in name:
        continue
    out_per_claim = t["completion"] / max(s["items"], 1)  # output incl. reasoning per returned claim
    total = rin + gold * out_per_claim
    print(f"  {name}: {out_per_claim:.0f} output tok/claim x {gold} -> {total:,.0f} tokens, {total / TPD:.1f} days")

print("\nPROBES (3 identical calls, long shared prefix)")
for p in R["probes"]:
    for c in p["calls"]:
        u = c["usage"]
        print(f"  {p['model']}: prompt {u['prompt_tokens']} cached {(u.get('prompt_tokens_details') or {}).get('cached_tokens')}"
              f" completion {u['completion_tokens']} | {c.get('latency_ms')} ms | rate-limit headers "
              f"{(c['ratelimit_headers'] if 'ratelimit_headers' in c else {k: v for k, v in c.items() if 'limit' in k or 'remaining' in k}) or 'none'}")

print("\nSAMPLE CLAIMS (routed set, seed 0)")
for c in random.Random(0).sample(claims, min(10, len(claims))):
    print(f"- [{c['model'].split('/')[-1]}] ({c['subject']['name']} | {c['relation']} | {c['object']['name']}) "
          f"p={c['properties']} k={c['confidence']}\n    \"{c['evidence']['text']}\" (doc {c['evidence']['doc_id']})")
