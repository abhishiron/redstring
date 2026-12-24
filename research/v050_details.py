"""v0.5.0 results details, from the result rows only (no call): per-type 95% bootstrap intervals, the 12 non-news
questions one by one, and (descriptive, added after the results) ASKH vs ASK1, HYBS and BM25 on the 527 tuning
questions and the other 240 dev questions.

python -m research.v050_details      writes results/v050/details.json and prints the tables
"""
import json
from pathlib import Path

import numpy as np

from research import v050_eval as ev
from research.phase7 import ci, mcnemar, resamples

OUT = Path("results/v050")


def by_type_ci(dev: dict) -> dict:
    """Accuracy and 95% interval per question type, same bootstrap as research.phase7.ci (seed 0)."""
    res = {}
    for s in ev.SYSTEMS:
        res[s] = {}
        for t in ev.DEV_COUNTS:
            x = np.array([r["correct"] for i, r in sorted(dev[s].items()) if r["type"] == t], dtype=float)
            res[s][t] = [round(float(x.mean()), 4)] + [round(v, 4) for v in ci(x, resamples(len(x)))]
    return res


def tuning_split(dev: dict, tuning: set) -> dict:
    """ASKH vs ASK1, and (added later) ASKH vs HYBS and ASKH vs BM25, on all dev questions, the tuning questions
    (used in Step 0 and the gate), the rest of the dev split, and the rest's answerable questions."""
    other = sorted(set(dev["ask1"]) - tuning)
    res = {}
    for name, ids in (("all_767", sorted(dev["ask1"])), ("tuning_527", sorted(tuning)), ("other_240", other),
                      ("other_240_answerable", [i for i in other if dev["ask1"][i]["type"] != "null_query"])):
        c = {s: [dev[s][i]["correct"] for i in ids] for s in ("ask1", "askh", "hybs", "bm25")}
        res[name] = {"n": len(ids)} | {s: round(float(np.mean(v)), 4) for s, v in c.items()} | {
            f"askh_vs_{s}": mcnemar(c["askh"], c[s]) for s in ("ask1", "hybs", "bm25")}
    return res


def nonnews_table(questions: list[dict]) -> dict:
    qs = {q["id"]: q for q in questions}
    table: dict = {}
    for s in ev.SYSTEMS:
        for i, r in ev.load_rows(OUT / f"nonnews_{s}.jsonl").items():
            table.setdefault(i, {"group": qs[i]["group"], "gold": qs[i]["answer"]})[s] = {
                "reached": r["reached"], "pred": r["pred"], "correct": r["correct"]}
    return dict(sorted(table.items()))


def main() -> int:
    from research.data import load_multihop_questions
    from research.entity_retrieval import tuning_ids
    dev = {s: ev.load_rows(OUT / f"dev_{s}.jsonl") for s in ev.SYSTEMS}
    tuning = set(tuning_ids(load_multihop_questions()))
    assert len(tuning) == 527 and tuning <= set(dev["ask1"]) and len(dev["ask1"]) == ev.N_DEV
    from research.nonnews import QUESTIONS
    res = {"by_type_ci": by_type_ci(dev), "tuning_split": tuning_split(dev, tuning),
           "nonnews": nonnews_table(json.loads(QUESTIONS.read_text(encoding="utf-8"))),
           "spend": json.loads((OUT / "spend.json").read_text(encoding="utf-8"))}
    (OUT / "details.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("by_type_ci", "tuning_split")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
