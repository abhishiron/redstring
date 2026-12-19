"""Can a fixed score threshold mark weak search results? (pre-release check for the MCP search tool's weak_match hint)

python -m research.weak_match   -> prints the numbers, writes results/weak_match.json. Retrieval only, no LLM calls.

Set: the 567 tuning questions (527 answerable + 40 null dev questions outside the frozen 200; phase5_grade.multihop_ids).
The frozen 200 and the test split are not read. Index: the MultiHop package index (data/multihop_md, words-v1), the
one the MCP server serves; scores are the tool's own (cosine of the raw question against every chunk).

Measured:
- answerable: score of the best gold-evidence chunk (a chunk containing a gold evidence fact, spaces removed, as in
  research.recall); questions whose facts all cross chunk boundaries are counted and left out;
- null: score of the top-1 chunk (what a caller would see first).

Criterion, fixed before the first run: a threshold T separates them "reasonably" if some T flags (score < T) at least
50% of the null questions' top-1 passages while flagging at most 5% of the answerable questions' best gold-evidence
chunks. If no T does, weak_match is not shipped.
"""
import json
from pathlib import Path

import numpy as np

from redstring import vector

OUT = Path("results/weak_match.json")
MAX_GOLD_FLAGGED, MIN_NULL_FLAGGED = 0.05, 0.50


def _squash(s: str) -> str:
    return s.replace(" ", "").replace("\n", "")


def main():
    from research.data import load_multihop_questions
    from research.phase5_bench import _rs
    from research.phase5_grade import multihop_ids
    questions = load_multihop_questions()
    ids = multihop_ids(questions)
    s = _rs("words-v1").searcher()
    texts = [_squash(c["text"]) for c in s.chunks]
    gold, null, unmatched = [], [], 0
    for i in ids:
        q = questions[i]
        sims = s.vecs @ vector.embed_query(q["query"])
        if q["question_type"] == "null_query":
            null.append(float(sims.max()))
            continue
        facts = [_squash(e["fact"]) for e in q["evidence_list"]]
        hit = [ci for ci, t in enumerate(texts) if any(f in t for f in facts)]
        if not hit:
            unmatched += 1
            continue
        gold.append(float(max(sims[ci] for ci in hit)))
    gold_a, null_a = np.array(gold), np.array(null)
    # AUC: chance a null top-1 scores below an answerable question's best gold chunk
    auc = float(np.mean([[n < g for g in gold_a] for n in null_a]) + 0.5 * np.mean([[n == g for g in gold_a]
                                                                                  for n in null_a]))
    grid = []
    for t in np.round(np.arange(0.40, 0.80, 0.01), 2):
        grid.append({"threshold": float(t), "gold_flagged": float(np.mean(gold_a < t)),
                     "null_flagged": float(np.mean(null_a < t))})
    ok = [g for g in grid if g["gold_flagged"] <= MAX_GOLD_FLAGGED and g["null_flagged"] >= MIN_NULL_FLAGGED]
    pct = lambda a: {p: round(float(np.percentile(a, p)), 4) for p in (5, 25, 50, 75, 95)}  # noqa: E731
    out = {"set": "567 tuning (527 answerable + 40 null, dev, not the frozen 200)", "index": "data/multihop_md words-v1",
           "n_gold": len(gold), "n_gold_unmatched": unmatched, "n_null": len(null),
           "gold_best_chunk_percentiles": pct(gold_a), "null_top1_percentiles": pct(null_a), "auc": round(auc, 3),
           "criterion": f"some T with gold_flagged <= {MAX_GOLD_FLAGGED} and null_flagged >= {MIN_NULL_FLAGGED}",
           "passing_thresholds": ok, "verdict": "ship weak_match" if ok else "no threshold: description only",
           "grid": grid}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "grid"}, indent=1))
    for g in grid[::5]:
        print(g)
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
