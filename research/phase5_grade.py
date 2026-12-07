"""Phase 5 Part 2 Step 3: rule-based grade_evidence vs the abstention baselines (design
docs/phase5_part2_steps23_design.md section 5). Dev split only; W&B gpt-oss-120b, temperature 0, cached.

python -m research.phase5_grade run --set multihop|northstar --profile v0.1|v0.2 --style answer|label
python -m research.phase5_grade report

Each run asks with grade_evidence=True (no extra call; the answer is unchanged) and stores the grade next to the
baseline abstention flag of that run. MultiHop: 527 answerable tuning questions + the null dev questions outside
the frozen 200. Label runs use the frozen decompose prompt v2 (as the label benchmark does); answer runs use the
profile's own settings. The grade is always compared on the context of the run it came from.
"""
import argparse
import datetime
import json
import os
import random
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from research.evaluate import code_commit, sample_dev

OUT = Path("results/phase5_grade")
# fixed in design section 5
FREEFORM_ABSTAIN = re.compile(
    r"(?i)do not answer this|insufficient information|(?:is|are|was|were) not (?:recorded|established|stated|"
    r"mentioned|provided|specified|available)|do(?:es)? not (?:record|establish|state|mention|provide|contain|"
    r"specify|say)|no (?:information|record|mention)|cannot (?:be )?(?:determine|establish|confirm)")
NS_ABSTAIN = {"7", "11", "12", "S01", "S02", "S03", "S06"}
NS_PARTIAL = {"6", "8", "S04", "S05", "S07"}
PROBES = Path("research/eval_sets/northstar/probes_scope.json")


def multihop_ids(questions) -> list[int]:
    from research.entity_retrieval import tuning_ids
    frozen = set(sample_dev(questions, 50))
    null = [i for i in sample_dev(questions, 0) if i not in frozen and questions[i]["question_type"] == "null_query"]
    return tuning_ids(questions) + null


def _ask(rs, q, style, profile):
    kw = {"style": "label", "decompose_prompt": "v2"} if style == "label" else {}
    return rs.ask(q, provider="wandb", profile=profile, grade_evidence=True, **kw)


def _row(a, style):
    from redstring.answer import REFUSAL, normalize, parse_answer
    if style == "label":
        pred = parse_answer(a.text)
        abstain = pred is not None and normalize(pred) == normalize(REFUSAL)
    else:
        pred, abstain = None, bool(FREEFORM_ABSTAIN.search(a.text))
    g = a.evidence_grade
    return {"answer": a.text, "pred": pred, "baseline_abstain": abstain, "grade": g["grade"], "reasons": g["reasons"],
            "signals": g["signals"], "cached": a.cached, "cost_usd": a.cost_usd}


def run(which: str, profile: str, style: str):
    from research.phase4_tuning import WORKERS
    if which == "multihop":
        from research.data import load_multihop_questions
        from research.phase5_bench import _rs
        questions = load_multihop_questions()
        rs = _rs("words-v1")
        ids = multihop_ids(questions)
        with ThreadPoolExecutor(WORKERS) as ex:
            ans = list(ex.map(lambda i: _ask(rs, questions[i]["query"], style, profile), ids))
        rows = [{"id": i, "type": questions[i]["question_type"],
                 "label": "abstain" if questions[i]["question_type"] == "null_query" else "answerable",
                 **_row(a, style)} for i, a in zip(ids, ans)]
    else:
        from redstring import Redstring
        from research import northstar as ns
        os.environ["REDSTRING_CACHE"] = str(ns.CACHE)
        rs = Redstring(ns.CORPUS, db=ns.CORPUS / ".redstring" / "redstring.db", chunker="words-v1")
        rs.index()
        qs = ns.load_questions() + json.loads(PROBES.read_text(encoding="utf-8"))["probes"]
        rows = []
        for q in qs:
            qid = str(q["id"])
            lab = "abstain" if qid in NS_ABSTAIN else "partial" if qid in NS_PARTIAL else "answerable"
            rows.append({"id": qid, "question": q["question"], "label": lab,
                         **_row(_ask(rs, q["question"], style, profile), style)})
    out = {"date": datetime.date.today().isoformat(), "code_commit": code_commit(), "set": which,
           "profile": profile, "style": style, "chunker": "words-v1",
           "decompose_prompt": "v2 (frozen label prompt)" if style == "label" else "profile default",
           "n": len(rows), "new_answers": sum(not r["cached"] for r in rows),
           "cost_usd": round(sum(r["cost_usd"] or 0 for r in rows), 6), "rows": rows}
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{which}_{profile}_{style}.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}))


def j_stat(rows, pred) -> tuple[float, float, float]:
    pos = [r for r in rows if r["label"] == "abstain"]
    neg = [r for r in rows if r["label"] == "answerable"]
    tpr = sum(pred(r) for r in pos) / len(pos)
    fpr = sum(pred(r) for r in neg) / len(neg)
    return tpr, fpr, tpr - fpr


def paired_j_ci(rows, pa, pb, n=10_000, seed=0):
    """Bootstrap of J(pa) - J(pb); abstain and answerable questions resampled separately."""
    pos = [(pa(r), pb(r)) for r in rows if r["label"] == "abstain"]
    neg = [(pa(r), pb(r)) for r in rows if r["label"] == "answerable"]
    rng = random.Random(seed)
    ds = []
    for _ in range(n):
        p = [pos[rng.randrange(len(pos))] for _ in pos]
        q = [neg[rng.randrange(len(neg))] for _ in neg]
        ja = sum(x for x, _ in p) / len(p) - sum(x for x, _ in q) / len(q)
        jb = sum(y for _, y in p) / len(p) - sum(y for _, y in q) / len(q)
        ds.append(ja - jb)
    ds.sort()
    return ds[int(0.025 * n)], ds[int(0.975 * n) - 1]


MISSING = lambda r: r["grade"] == "missing"  # noqa: E731  the predicted abstention (design 4)
WEAK_OR_MISSING = lambda r: r["grade"] != "sufficient"  # noqa: E731  second operating point, reported only
BASE = lambda r: r["baseline_abstain"]  # noqa: E731


def _r(x):
    return round(x, 4)


def report():
    out = {"date": datetime.date.today().isoformat(), "code_commit": code_commit(), "profiles": {}}
    for profile in ("v0.1", "v0.2"):
        res = {}
        for which in ("multihop", "northstar"):
            runs = {s: json.loads((OUT / f"{which}_{profile}_{s}.json").read_text(encoding="utf-8"))["rows"]
                    for s in ("label", "answer")}
            per = {}
            for s, rows in runs.items():
                per[s] = {name: dict(zip(("tpr", "fpr", "j"), map(_r, j_stat(rows, f))))
                          for name, f in (("baseline", BASE), ("grade_missing", MISSING),
                                          ("grade_weak_or_missing", WEAK_OR_MISSING))}
                per[s]["grades"] = {lab: {g: sum(r["grade"] == g for r in rows if r["label"] == lab)
                                          for g in ("sufficient", "weak", "missing")}
                                    for lab in ("abstain", "answerable", "partial") if any(r["label"] == lab for r in rows)}
                reasons = {}
                for r in rows:
                    for x in r["reasons"]:
                        reasons.setdefault(x, {"abstain": 0, "answerable": 0, "partial": 0})[r["label"]] += 1
                per[s]["reasons"] = reasons
                lo, hi = paired_j_ci(rows, MISSING, BASE)
                per[s]["diff_missing_vs_baseline"] = {"point": _r(per[s]["grade_missing"]["j"] - per[s]["baseline"]["j"]),
                                                      "ci95": [_r(lo), _r(hi)]}
            best = max(("label", "answer"), key=lambda s: per[s]["baseline"]["j"])  # baseline J = the higher of the two
            d = per[best]["diff_missing_vs_baseline"]
            passed = d["ci95"][0] > 0 if which == "multihop" else d["point"] >= 0
            res[which] = {"baseline_style": best, "baseline_j": per[best]["baseline"]["j"],
                          "grade_j": per[best]["grade_missing"]["j"], "diff": d, "passed": passed, "by_style": per}
            if which == "northstar":
                res[which]["partial"] = [{"id": r["id"], "style": s, "grade": r["grade"], "reasons": r["reasons"],
                                          "answer": r["answer"]} for s in ("answer", "label") for r in runs[s]
                                         if r["label"] == "partial"]
        res["passed"] = res["multihop"]["passed"] and res["northstar"]["passed"]
        out["profiles"][profile] = res
    out["kept"] = all(p["passed"] for p in out["profiles"].values())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    for p, res in out["profiles"].items():
        for w in ("multihop", "northstar"):
            x = res[w]
            print(p, w, "baseline", x["baseline_style"], x["baseline_j"], "grade", x["grade_j"], x["diff"],
                  "PASS" if x["passed"] else "FAIL")
    print("kept:", out["kept"])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--set", dest="which", choices=("multihop", "northstar"), required=True)
    r.add_argument("--profile", choices=("v0.1", "v0.2"), required=True)
    r.add_argument("--style", choices=("answer", "label"), required=True)
    sub.add_parser("report")
    a = ap.parse_args()
    run(a.which, a.profile, a.style) if a.cmd == "run" else report()


if __name__ == "__main__":
    main()
