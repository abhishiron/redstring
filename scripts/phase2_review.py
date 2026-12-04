"""Review an extract-v2 measurement: claims per article, type-rule and grounding pass rates, statuses, cost, rejection
reasons, and N sample claims with their evidence sentences for manual checking.
python scripts/phase2_review.py results/phase2_measure_5articles_wandb_extract-v2.json [N]"""
import json
import random
import sys
from collections import Counter

PRICE = {"openai/gpt-oss-20b": (0.05, 0.20), "openai/gpt-oss-120b": (0.15, 0.60)}  # W&B USD / 1M tokens, 2026-12-04
CORPUS_TOKENS = 1_381_153  # all 609 article bodies, o200k_base (docs/phase2_extraction_design.md)
# Type rules: the schema's type table, entity-not-clause, enums (status, relation). Everything else is grounding.
TYPE_RULES = ("unknown_relation", "unknown_type", "type_not_allowed", "entity_is_clause", "same_entity", "invalid_claim")


def is_type_rule(reason: str) -> bool:
    return reason.startswith(TYPE_RULES)


def main(path, n_samples=20):
    from redstring.chunking import n_tokens
    from redstring.data import load_multihop_corpus

    R = json.load(open(path, encoding="utf-8"))
    docs = load_multihop_corpus()
    arts = [a["id"] for a in R["articles"]]
    body = sum(n_tokens(docs[i]["body"]) for i in arts)
    print(f"{R['provider']} {R['models']} prompt {R['prompt_version']} ({R['prompt_tokens']} tokens), "
          f"{len(arts)} articles, {body:,} body tokens")
    for name, rows in R["runs"].items():
        calls = [c for r in rows for c in r["calls"]]
        claims = [c for r in rows for c in r["claims"]]
        reasons = [x["reason"] for r in rows for x in r["rejected"]]
        items = len(claims) + len(reasons)
        type_rej = sum(map(is_type_rule, reasons))
        cost = sum((c["usage"]["prompt_tokens"] * PRICE[c["model"]][0] + c["usage"]["completion_tokens"]
                    * PRICE[c["model"]][1]) / 1e6 for c in calls if c["usage"])
        prompt = sum(c["usage"]["prompt_tokens"] for c in calls if c["usage"])
        completion = sum(c["usage"]["completion_tokens"] for c in calls if c["usage"])
        print(f"\n== {name}: {len(rows)} packs, {len(calls)} calls, failed packs {sum(r['failed'] for r in rows)}, "
              f"JSON retries {sum(c['attempt'] > 1 for c in calls)}")
        print(f"claims kept {len(claims)} of {items} returned -> {len(claims) / len(arts):.1f} per article")
        print(f"type-rule pass {1 - type_rej / max(items, 1):.0%} ({type_rej} rejected); grounding pass "
              f"{len(claims) / max(items - type_rej, 1):.0%} of type-valid "
              f"({len(reasons) - type_rej} rejected); overall {len(claims) / max(items, 1):.0%}")
        print("by article:", dict(Counter(c["evidence"]["doc_id"] for c in claims)))
        print("statuses:", dict(Counter(c["status"] for c in claims)), "| edges (asserted):",
              sum(c["status"] == "asserted" for c in claims))
        print("relations:", dict(Counter(c["relation"] for c in claims).most_common()))
        print("rejections:", dict(Counter(reasons).most_common()))
        print(f"tokens: {prompt:,} prompt + {completion:,} completion; cost ${cost:.4f}; "
              f"all 609 articles ~${cost * CORPUS_TOKENS / body:.2f}")
        print(f"\n-- {n_samples} sample claims (seed 0)")
        for k, c in enumerate(random.Random(0).sample(claims, min(n_samples, len(claims))), 1):
            print(f"{k}. ({c['subject']['name']} [{c['subject']['type']}] | {c['relation']} | {c['object']['name']} "
                  f"[{c['object']['type']}]) status={c['status']} p={c['properties']} k={c['confidence']}\n"
                  f"   doc {c['evidence']['doc_id']}: \"{c['evidence']['text']}\"")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 20)
