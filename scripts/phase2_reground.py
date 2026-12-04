"""Re-check the kept claims of a stored full-corpus extraction against the current news grounding rules (no LLM
calls) and rewrite the file in place: claims that now fail move to the pack's `rejected` list with their reason and
"stage": "reground". Records counts under meta.reground and reports which spot-check claims
(results/phase2_precision40.json) were dropped.
python scripts/phase2_reground.py results/phase2_claims_all_wandb_extract-v4.json"""
import json
import sys
from collections import Counter
from pathlib import Path

from redstring.claims import Claim
from redstring.data import load_multihop_corpus
from redstring.grounding import check
from redstring.schema import load_schema


def main(path):
    p = Path(path)
    R = json.loads(p.read_text(encoding="utf-8"))
    docs, schema = load_multihop_corpus(), load_schema("news")
    before = sum(len(r["claims"]) for r in R["rows"])
    dropped, by_rel, by_reason, dropped_keys = 0, Counter(), Counter(), set()
    for r in R["rows"]:
        keep = []
        for c in r["claims"]:
            reason = check(Claim.model_validate(c), docs[r["article"]]["body"], schema)
            if reason is None:
                keep.append(c)
                continue
            dropped += 1
            by_rel[c["relation"]] += 1
            by_reason[reason] += 1
            dropped_keys.add((r["article"], c["subject"]["name"], c["relation"], c["object"]["name"],
                              c["evidence"]["start"]))
            r["rejected"].append({"reason": reason, "item": c, "stage": "reground"})
        r["claims"] = keep
    per_article = Counter()
    for r in R["rows"]:
        per_article[r["article"]] += len(r["claims"])
    after = sum(per_article.values())
    zero = sum(1 for i in range(len(docs)) if per_article[i] == 0)
    totals = Counter(c["relation"] for r in R["rows"] for c in r["claims"]) + by_rel
    R["meta"]["reground"] = {"grounding": schema.grounding, "claims_before": before, "claims_after": after,
                             "dropped": dropped, "by_relation": dict(by_rel.most_common()),
                             "by_reason": dict(by_reason.most_common()), "claims_per_article": after / len(docs),
                             "zero_claim_articles": zero}
    p.write_text(json.dumps(R, ensure_ascii=False), encoding="utf-8")
    print(f"grounding {schema.grounding}: {before} -> {after} claims, dropped {dropped} ({dropped / before:.1%}); "
          f"{after / len(docs):.2f} per article; {zero} articles with none")
    print("by reason:", dict(by_reason.most_common()))
    print("dropped by relation (dropped / before):")
    for k, n in by_rel.most_common():
        print(f"  {k:<16} {n:>4} / {totals[k]:<4} {n / totals[k]:.0%}")
    spot = json.loads(Path("results/phase2_precision40.json").read_text(encoding="utf-8"))["claims"]
    print("spot check (40 graded claims) now dropped:")
    for x in spot:
        ev_start = next((c["evidence"]["start"] for r in R["rows"] if r["article"] == x["article"]
                         for c in r["claims"] + [y["item"] for y in r["rejected"] if y.get("stage") == "reground"]
                         if c["subject"]["name"] == x["subject"] and c["object"]["name"] == x["object"]
                         and c["relation"] == x["relation"] and c["evidence"]["text"] == x["evidence"]), None)
        if (x["article"], x["subject"], x["relation"], x["object"], ev_start) in dropped_keys:
            print(f"  #{x['n']} {x['grade']}: {x['subject']} -{x['relation']}-> {x['object']} | {x['evidence'][:60]}")


if __name__ == "__main__":
    main(sys.argv[1])
