"""Apply extract.mark_reported to a stored full-corpus extraction (no LLM calls) and rewrite the file in place.
Claims whose evidence credits a source other than their subject ("per X", "according to X", "X reports") go from
asserted to reported_by_other. Records the counts under meta.status_fix.
python scripts/phase2_mark_reported.py results/phase2_claims_all_wandb_extract-v4.json"""
import json
import sys
from collections import Counter
from pathlib import Path

from redstring.claims import Claim
from redstring.extract import credited_sources, mark_reported


def main(path):
    p = Path(path)
    R = json.loads(p.read_text(encoding="utf-8"))
    changed, by_rel, examples, credited_other = 0, Counter(), [], Counter()
    for r in R["rows"]:
        claims = [Claim.model_validate(c) for c in r["claims"]]
        new = mark_reported(claims)
        for old, c in zip(claims, new):
            if credited_sources(old.evidence.text) and old.status not in ("asserted", "reported_by_other"):
                credited_other[old.status] += 1  # left alone by design
            if c.status != old.status:
                changed += 1
                by_rel[c.relation] += 1
                if len(examples) < 8:
                    examples.append(f"{c.subject.name} -{c.relation}-> {c.object.name} | {c.evidence.text[:140]}")
        r["claims"] = [c.model_dump() for c in new]
    total = sum(len(r["claims"]) for r in R["rows"])
    statuses = Counter(c["status"] for r in R["rows"] for c in r["claims"])
    R["meta"]["status_fix"] = {"changed_to_reported_by_other": changed, "by_relation": dict(by_rel.most_common()),
                               "credited_but_other_status_kept": dict(credited_other), "statuses_after": dict(statuses)}
    p.write_text(json.dumps(R, ensure_ascii=False), encoding="utf-8")
    print(f"{changed} of {total} claims asserted -> reported_by_other; by relation {dict(by_rel.most_common())}")
    print("credited but other status kept:", dict(credited_other), "| statuses now:", dict(statuses))
    print("\n".join(examples))


if __name__ == "__main__":
    main(sys.argv[1])
