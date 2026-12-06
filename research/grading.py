"""Blind A/B grading of two harness runs, and the Round 3 grading package.

python -m research.grading pairs --a v0.1_wandb --b v0.2_wandb --out results/northstar/ab_r12 [--seed 7]
    Per question, the two runs' shown answers (answer text and its Sources list) in random order as X and Y, with the
    question, the expected answer, the gold evidence lines and the cited passages. Writes pairs.md (what the grader
    reads), grades_template.json (what the grader fills in) and key.json (which run is X; the grader must not open it).
python -m research.grading unblind --dir results/northstar/ab_r12
    Joins grades.json with key.json: per-run scores, per-question wins/ties/losses, pass rate (score >= 8).
python -m research.grading package --questions Q.json --expected E.json --a RUN --b RUN --out DIR [--seed N]
    Round 3: the same pairs from runs on the Round 3 questions, for a fresh grading session. Q.json and E.json are
    read only when this command runs (it is run after Round 3 is unsealed, not before); nothing here opens them.

Grading follows the Round 2 rubric (research/eval_sets/northstar/reports/round2_evaluation.md): factual 0-4,
evidence 0-3, completeness 0-2, calibration 0-1; score = their sum (0-10); pass = score >= 8.
"""
import argparse
import json
import random
from pathlib import Path

from research.northstar import OUT_DIR, ROOT, load_questions

RUBRIC = {"factual": 4, "evidence": 3, "completeness": 2, "calibration": 1}
PASS = 8
INSTRUCTIONS = """# Grading instructions

You grade pairs of answers (X and Y) from two versions of a question-answering system over the same documents. You do
not know which version wrote which answer, and the order was randomised per question; do not try to infer it.

For each answer give, following the expected answer and the source passages (where they disagree, follow the
passages):
- factual (0-4): are the claims true to the documents? Proposals stated as decisions, a pre-event note used to
  conclude an event's outcome, wrong numbers or percent vs percentage points are factual errors.
- evidence (0-3): does each cited passage state what its sentence says? A sentence marked "[unsupported]" is the
  system flagging its own claim; judge the claim and the citation as written.
- completeness (0-2): does it cover what the expected answer requires?
- calibration (0-1): does it say what the documents do not establish, without hedging what they do?
Then a preference: "X", "Y" or "tie", and a one-line note. Fill in grades.json (a copy of grades_template.json).
"""


def _load_run(name: str) -> dict:
    return {r["id"]: r for r in json.loads((OUT_DIR / f"{name}.json").read_text(encoding="utf-8"))["rows"]}


def shown(row: dict) -> str:
    """What the CLI shows: the answer and its Sources list."""
    src = "\n".join(f"[{c['n']}] {c['path']}:{c['lines'][0]}-{c['lines'][1]}" for c in row["citations"])
    return row["answer"].strip() + ("\n\nSources:\n" + src if src else "")


def cited_passages(row: dict) -> str:
    nums = {c["n"] for c in row["citations"]}
    return "\n\n".join(p for p in row["context"] if any(p.startswith(f"[{n}]") for n in nums))


def build(questions: list[dict], a: dict, b: dict, a_name: str, b_name: str, out: Path, seed: int):
    rng = random.Random(seed)
    order = [q for q in questions if q["id"] in a and q["id"] in b]
    rng.shuffle(order)  # question order randomised too, so position does not reveal anything
    out.mkdir(parents=True, exist_ok=True)
    key, md, template = {"seed": seed, "pairs": {}}, [INSTRUCTIONS], []
    for i, q in enumerate(order, 1):
        x_is_a = rng.random() < 0.5
        rx, ry = (a, b) if x_is_a else (b, a)
        key["pairs"][str(i)] = {"id": q["id"], "X": a_name if x_is_a else b_name, "Y": b_name if x_is_a else a_name}
        md += [f"\n---\n\n## Pair {i}\n\n**Question:** {q['question']}\n\n**Expected:** {q['expected']}\n",
               "**Gold evidence:** " + "; ".join(map(str, q.get("evidence") or [])) + "\n"]
        if q.get("fail_if"):
            md.append(f"**Fail if:** {q['fail_if']}\n")
        for tag, r in (("X", rx[q["id"]]), ("Y", ry[q["id"]])):
            md += [f"\n### Answer {tag}\n\n```text\n{shown(r)}\n```\n",
                   f"\n<details><summary>Passages cited by {tag}</summary>\n\n```text\n{cited_passages(r)}\n```\n"
                   f"</details>\n"]
        template.append({"pair": i, "X": dict.fromkeys(RUBRIC, None), "Y": dict.fromkeys(RUBRIC, None),
                         "preference": None, "note": ""})
    (out / "pairs.md").write_text("\n".join(md), encoding="utf-8")
    (out / "grades_template.json").write_text(json.dumps(template, indent=1), encoding="utf-8")
    (out / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    (out / "INSTRUCTIONS.md").write_text(INSTRUCTIONS, encoding="utf-8")
    print(f"{len(order)} pairs -> {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")


def score(g: dict) -> float:
    for k, top in RUBRIC.items():
        if g.get(k) is None or not 0 <= g[k] <= top:
            raise ValueError(f"{k} must be 0-{top}, got {g.get(k)!r}")
    return sum(g[k] for k in RUBRIC)


def unblind(d: Path, key_path: Path | None = None) -> dict:
    key = json.loads((key_path or d / "key.json").read_text(encoding="utf-8"))["pairs"]
    grades = json.loads((d / "grades.json").read_text(encoding="utf-8"))
    runs = sorted({v for p in key.values() for v in (p["X"], p["Y"])})
    per = {r: [] for r in runs}
    rows, wins = [], {r: 0 for r in runs} | {"tie": 0}
    for g in grades:
        k = key[str(g["pair"])]
        sx, sy = score(g["X"]), score(g["Y"])
        per[k["X"]].append(sx)
        per[k["Y"]].append(sy)
        pref = g["preference"]
        winner = k[pref] if pref in ("X", "Y") else "tie"
        wins[winner] += 1
        rows.append({"id": k["id"], k["X"]: sx, k["Y"]: sy, "preference": winner, "note": g.get("note", "")})
    out = {"runs": {r: {"mean": round(sum(v) / len(v), 2), "pass": sum(s >= PASS for s in v), "n": len(v)}
                    for r, v in per.items()},
           "preference": wins, "rows": sorted(rows, key=lambda r: r["id"])}
    (d / "unblinded.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("runs", "preference")}, indent=1))
    return out


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pairs")
    p.add_argument("--a", required=True)
    p.add_argument("--b", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--seed", type=int, default=7)
    u = sub.add_parser("unblind")
    u.add_argument("--dir", required=True)
    u.add_argument("--key", help="default: <dir>/key.json")
    k = sub.add_parser("package")
    k.add_argument("--questions", required=True, help="Round 3 questions (list of {id, question})")
    k.add_argument("--expected", required=True, help="Round 3 expected answers ({id: {expected, evidence, fail_if}})")
    k.add_argument("--a", required=True)
    k.add_argument("--b", required=True)
    k.add_argument("--out", required=True)
    k.add_argument("--seed", type=int, required=True)
    a = ap.parse_args()
    if a.cmd == "pairs":
        build(load_questions(), _load_run(a.a), _load_run(a.b), a.a, a.b, Path(a.out).resolve(), a.seed)
    elif a.cmd == "unblind":
        unblind(Path(a.dir), Path(a.key) if a.key else None)
    else:
        qs = json.loads(Path(a.questions).read_text(encoding="utf-8"))
        exp = json.loads(Path(a.expected).read_text(encoding="utf-8"))
        qs = [{**q, **exp[str(q["id"])]} for q in qs]
        out = Path(a.out).resolve()
        build(qs, _load_run(a.a), _load_run(a.b), a.a, a.b, out, a.seed)
        # the grading session gets pairs.md, INSTRUCTIONS.md and grades_template.json; key.json stays with the user
        sealed_key = out.parent / f"{out.name}_KEY_do_not_share"
        sealed_key.mkdir(exist_ok=True)
        (out / "key.json").replace(sealed_key / "key.json")
        print(f"key moved to {sealed_key}: give the grader only {out}")


if __name__ == "__main__":
    main()
