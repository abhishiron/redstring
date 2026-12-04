"""Add grounding_distance (same_sentence | adjacent | document) to every stored kept claim, news and Re-DocRED, with
no LLM calls, rewriting the files in place; report the distribution overall and per relation, and precision on the
graded 40-claim sample split by distance.
python scripts/phase2_distance.py"""
import json
from collections import Counter, defaultdict
from pathlib import Path

from redstring.claims import Claim
from redstring.data import load_multihop_corpus, load_redocred
from redstring.grounding import grounding_distance
from redstring.redocred import doc_text

NEWS = Path("results/phase2_claims_all_wandb_extract-v4.json")
KINDS = ("same_sentence", "adjacent", "document")


def dist(claim: dict, text: str) -> str:
    c = Claim.model_validate({k: v for k, v in claim.items() if k not in ("resolved", "correct")})
    return grounding_distance(c, text)


def show(title: str, rows: list[tuple[str, str]], top: int | None = None):
    total = Counter(d for _, d in rows)
    print(f"\n{title}: {len(rows)} claims | " + " | ".join(f"{k} {total[k]} ({total[k] / len(rows):.1%})" for k in KINDS))
    per = defaultdict(Counter)
    for rel, d in rows:
        per[rel][d] += 1
    for rel, c in sorted(per.items(), key=lambda kv: -sum(kv[1].values()))[:top]:
        n = sum(c.values())
        print(f"  {rel:<50} {n:>5}  " + "  ".join(f"{c[k] / n:>4.0%}" for k in KINDS))
    return {"overall": {k: total[k] for k in KINDS},
            "per_relation": {r: {k: c[k] for k in KINDS} for r, c in per.items()}}


def main():
    report = {}
    docs = load_multihop_corpus()
    R = json.loads(NEWS.read_text(encoding="utf-8"))
    rows = []
    for r in R["rows"]:
        for c in r["claims"]:
            c["grounding_distance"] = dist(c, docs[r["article"]]["body"])
            rows.append((c["relation"], c["grounding_distance"]))
    report["news"] = show("news, 609 articles", rows)
    R["meta"]["grounding_distance"] = report["news"]["overall"]
    NEWS.write_text(json.dumps(R, ensure_ascii=False), encoding="utf-8")

    texts = {s: {d["title"]: doc_text(d) for d in load_redocred(s)} for s in ("dev", "test")}
    for path in sorted(Path("results").glob("redocred_*.json")):
        R = json.loads(path.read_text(encoding="utf-8"))
        split = R["meta"].get("split", "test")  # extract-v3 runs predate --split and used test
        rows = []
        for c in R["claims"]:
            c["grounding_distance"] = dist(c, texts[split][c["evidence"]["doc_id"]])
            rows.append((c["relation"], c["grounding_distance"]))
        R["meta"]["grounding_distance"] = dict(Counter(d for _, d in rows))
        path.write_text(json.dumps(R, indent=1, ensure_ascii=False), encoding="utf-8")
        if "final" in path.name:
            report[path.stem] = show(path.stem, rows, top=10)

    # precision on the graded sample by distance
    news = {(r["article"], c["subject"]["name"], c["relation"], c["object"]["name"], c["evidence"]["text"]):
            c["grounding_distance"] for r in json.loads(NEWS.read_text(encoding="utf-8"))["rows"] for c in r["claims"]}
    P = json.loads(Path("results/phase2_precision40.json").read_text(encoding="utf-8"))
    split = defaultdict(Counter)
    for x in P["claims"]:
        x["grounding_distance"] = news[(x["article"], x["subject"], x["relation"], x["object"], x["evidence"])]
        split[x["grounding_distance"]][x["grade"]] += 1
    P["by_grounding_distance"] = {k: dict(split[k]) for k in KINDS}
    Path("results/phase2_precision40.json").write_text(json.dumps(P, indent=1, ensure_ascii=False), encoding="utf-8")
    print("\n40-claim sample by distance (correct / borderline / wrong):")
    for k in KINDS:
        c = split[k]
        n = sum(c.values())
        print(f"  {k:<14} n={n:>2}  {c['correct']} / {c['borderline']} / {c['wrong']}"
              + (f"  correct {c['correct'] / n:.0%}" if n else ""))
    Path("results/phase2_grounding_distance.json").write_text(json.dumps(report, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
