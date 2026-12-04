"""Gold-evidence coverage of the extracted claims on MultiHop-RAG dev (design doc section 9).
Each gold `fact` is located in its article (whitespace-insensitive). A fact is covered when a kept claim from that
article has an evidence span overlapping at least half the fact, or lying entirely inside it. Reported per question
type: % of facts covered and % of questions with every fact covered, on the 200 Phase 1 questions (50 per type)
and on the whole dev split. Null questions have no evidence and are left out.
python scripts/phase2_coverage.py results/phase2_claims_all_wandb_extract-v4.json"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from redstring.data import load_multihop_corpus, load_multihop_questions, load_split
from redstring.evaluate import sample_dev


def locate(fact: str, body: str) -> tuple[int, int] | None:
    m = re.search(r"\s+".join(map(re.escape, fact.split())), body)
    return (m.start(), m.end()) if m else None


def covers(span: tuple[int, int], fact: tuple[int, int]) -> bool:
    overlap = min(span[1], fact[1]) - max(span[0], fact[0])
    return overlap * 2 >= fact[1] - fact[0] or (span[0] >= fact[0] and span[1] <= fact[1] and overlap > 0)


def coverage(qids: list[int], questions, docs, spans) -> dict:
    url = {d["url"]: i for i, d in enumerate(docs)}
    by_type = defaultdict(lambda: {"questions": 0, "all_covered": 0, "facts": 0, "covered": 0, "unlocated": 0})
    for qi in qids:
        q = questions[qi]
        if not q["evidence_list"]:
            continue
        t = by_type[q["question_type"]]
        t["questions"] += 1
        hits = []
        for e in q["evidence_list"]:
            art = url[e["url"]]
            loc = locate(e["fact"], docs[art]["body"])
            t["facts"] += 1
            t["unlocated"] += loc is None
            hits.append(loc is not None and any(covers(s, loc) for s in spans.get(art, ())))
        t["covered"] += sum(hits)
        t["all_covered"] += all(hits)
    total = {k: sum(t[k] for t in by_type.values()) for k in ("questions", "all_covered", "facts", "covered", "unlocated")}
    out = {**dict(sorted(by_type.items())), "all": total}
    for t in out.values():
        t["fact_coverage"] = t["covered"] / t["facts"] if t["facts"] else 0.0
        t["question_coverage"] = t["all_covered"] / t["questions"] if t["questions"] else 0.0
    return out


def main(path):
    R = json.load(open(path, encoding="utf-8"))
    docs, questions = load_multihop_corpus(), load_multihop_questions()
    spans = defaultdict(list)
    for r in R["rows"]:
        for c in r["claims"]:
            spans[r["article"]].append((c["evidence"]["start"], c["evidence"]["end"]))
    result = {"claims_file": path, "meta": R["meta"],
              "phase1_200": coverage(sample_dev(questions, 50), questions, docs, spans),
              "dev_all": coverage(load_split()["dev"], questions, docs, spans)}
    for name in ("phase1_200", "dev_all"):
        print(f"\n{name}: type, questions, facts, fact coverage, all facts covered")
        for t, v in result[name].items():
            print(f"  {t:<20} {v['questions']:>4} {v['facts']:>5}  {v['fact_coverage']:.1%}  {v['question_coverage']:.1%}"
                  f"{'  unlocated ' + str(v['unlocated']) if v['unlocated'] else ''}")
    out = Path(path.replace("phase2_claims_all", "phase2_coverage"))
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    assert covers((0, 10), (5, 12)) and not covers((0, 6), (5, 20)) and covers((6, 9), (5, 20))  # self-check
    main(sys.argv[1])
