"""Northstar regression harness: the 26 user-testing questions (Rounds 1-2) through the public package.

python -m research.northstar run --name v0.1_wandb       ask all 26 (W&B gpt-oss-120b, temperature 0, cached) and
                                                         save answers, contexts, citations, costs and the citation
                                                         check -> results/northstar/<name>.json
python -m research.northstar citecheck-round2            citation check on the recorded Round 2 Groq outputs, and its
                                                         agreement with the Round 2 citation scores
                                                         -> results/northstar/citecheck_round2.json

The corpus is research/eval_sets/northstar/corpus/ (26 documents; the dataset README is kept beside it, not indexed).
Rounds 1-2 are the design set: these runs check for regressions, they cannot show that a fix works (Round 3 does).
"""
import argparse
import datetime
import hashlib
import json
import os
import re
from pathlib import Path

from redstring import __version__
from research.citecheck import check_answer, corpus_names, spearman
from research.evaluate import code_commit

ROOT = Path(__file__).resolve().parents[1]
SET_DIR = ROOT / "research" / "eval_sets" / "northstar"
CORPUS = SET_DIR / "corpus"
RAW_R2 = SET_DIR / "round2_raw"
OUT_DIR = ROOT / "results" / "northstar"
CACHE = ROOT / ".redstring" / "cache"  # the research cache shared by every phase
# Round 2 report, "Recurring failure patterns" 1: citations not claim-level in Tests 13, 15, 21, 22, "also 12"
R2_CITATION_PROBLEM = {12, 13, 15, 21, 22}


def load_questions() -> list[dict]:
    return json.loads((SET_DIR / "questions.json").read_text(encoding="utf-8"))["questions"]


def names() -> set[str]:
    return corpus_names([p.read_text(encoding="utf-8") for p in sorted(CORPUS.glob("*.md"))])


def corpus_sha256() -> str:
    h = hashlib.sha256()
    for p in sorted(CORPUS.glob("*.md")):
        h.update(p.name.encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


def part_files(parts: list[str]) -> list[str]:
    """Files of context parts in context order, each once."""
    out = []
    for p in parts:
        m = re.match(r"\[\d+\] (\S+?) lines ", p)
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


def gold_in_context(gold: list[str], files: list[str]) -> str:
    if not gold:
        return "n/a"  # questions without gold files (Round 3 before grading)
    have = sum(g in files for g in gold)
    return "all" if have == len(gold) else "some" if have else "none"


def run(name: str, provider: str, ids: list[int] | None, profile: str = "v0.1", overrides: dict | None = None,
        chunker: str = "words-v1", verify_llm: bool = False, questions: Path | None = None, corpus: Path | None = None):
    """questions: another question file ([{id, question, gold_files?}], e.g. Round 3 once unsealed)."""
    from redstring import Redstring

    os.environ["REDSTRING_CACHE"] = str(CACHE)
    global CORPUS
    if corpus:  # another document folder (e.g. Round 3's); its index goes under results/, never into that folder
        CORPUS = Path(corpus).resolve()
        db = OUT_DIR / "index" / f"{CORPUS.name}-{chunker}.db"
    else:
        db = CORPUS / ".redstring" / ("redstring.db" if chunker == "words-v1" else f"redstring-{chunker}.db")
    rs = Redstring(CORPUS, db=db, chunker=chunker)
    report = rs.index()
    qs = load_questions() if questions is None else json.loads(Path(questions).read_text(encoding="utf-8"))
    qs = qs["probes"] if isinstance(qs, dict) else qs  # probe files: {"about": ..., "probes": [...]}
    qs = [{"round": None, "gold_files": [], **q} for q in qs if not ids or str(q["id"]) in ids]
    vocab = names()
    rows = []
    for q in qs:
        a = rs.ask(q["question"], provider=provider, profile=profile, verify_llm=verify_llm, **(overrides or {}))
        files = part_files(a.context)
        cc = check_answer(a.text, a.context, vocab)
        rows.append({"id": q["id"], "round": q["round"], "question": q["question"], "answer": a.text,
                     "citations": [{"n": c.n, "path": c.path, "lines": [c.line_start, c.line_end]} for c in a.citations],
                     "invalid_citations": a.invalid_citations, "sub_queries": a.sub_queries, "context": a.context,
                     "context_files": files, "gold_files": q["gold_files"],
                     "gold_in_context": gold_in_context(q["gold_files"], files),
                     "cited_files": sorted({c.path for c in a.citations}), "citecheck": cc,
                     "provider": a.provider, "model": a.model, "usage": a.usage, "cost_usd": a.cost_usd,
                     "cached": a.cached, "profile": a.profile, "settings": a.settings, "evidence": a.evidence,
                     "unsupported_count": a.unsupported_count, "verification": a.verification,
                     "latency_ms": a.latency_ms, "checks": run_checks(q, a.text),
                     "guard": a.guard, "uncited": a.uncited, "scope": getattr(a, "scope", None),
                     "scope_violations": getattr(a, "scope_violations", 0), "conflicts": getattr(a, "conflicts", None),
                     "detector": q.get("detector")})
        sc = getattr(a, "scope", None) or {}  # Answer.scope: removed in 0.5.0
        print(f"{q['id']:>3} {rows[-1]['gold_in_context']:<4} cc={cc['counts']} ${a.cost_usd} "
              f"{'cached' if a.cached else 'new'}"
              + (f" scope={sc.get('status')}/{sc.get('skip_reason') or sc.get('violations_found', 0)}" if sc else ""),
              flush=True)
    stats = rs.stats()
    out = {"name": name, "date": datetime.date.today().isoformat(), "code_commit": code_commit(),
           "package_version": __version__, "provider": provider, "model": rows[0]["model"] if rows else None,
           "settings": {"style": "answer", "budget": 2000, "profile": profile, "overrides": overrides or {},
                        "chunker": chunker, "verify_llm": verify_llm, "temperature": 0, "reasoning_effort": "low",
                        **(rows[0]["settings"] if rows else {})},
           "corpus": {"path": str(CORPUS.relative_to(ROOT)) if CORPUS.is_relative_to(ROOT) else CORPUS.name, "sha256": corpus_sha256(), "documents": stats["documents"],
                      "chunks": stats["chunks"], "index_added": len(report.added)},
           "summary": summarize(rows), "rows": rows}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"{name}.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps(out["summary"], indent=1))
    print(f"-> {path.relative_to(ROOT)}")


def run_checks(q: dict, answer: str) -> list[dict]:
    """questions.json "checks": a must regex has to match the answer, a must_not regex must not; failures are
    reviewed by hand (a regex cannot read)."""
    return [{"name": c["name"], "kind": c["kind"],
             "ok": bool(re.search(c["regex"], answer)) == (c["kind"] == "must")} for c in q.get("checks", [])]


def checks_report(names: list[str]):
    qs = {q["id"]: q for q in load_questions()}
    for name in names:
        rows = json.loads((OUT_DIR / f"{name}.json").read_text(encoding="utf-8"))["rows"]
        res = {r["id"]: run_checks(qs[r["id"]], r["answer"]) for r in rows if qs.get(r["id"], {}).get("checks")}
        fails = {i: [c["name"] for c in cs if not c["ok"]] for i, cs in res.items()}
        print(f"{name}: {sum(c['ok'] for cs in res.values() for c in cs)}/{sum(len(cs) for cs in res.values())} "
              f"checks pass; failing: {({i: f for i, f in fails.items() if f})}")


def summarize(rows: list[dict]) -> dict:
    counts = {k: sum(r["citecheck"]["counts"][k] for r in rows)
              for k in ("supported", "unsupported", "unchecked", "uncited")}
    checked = counts["supported"] + counts["unsupported"]
    return {"questions": len(rows),
            "new_answers": sum(not r["cached"] for r in rows),
            "cost_usd": round(sum(r["cost_usd"] or 0 for r in rows), 5),  # list price of every reply, cached or not
            "gold_in_context": {k: sum(r["gold_in_context"] == k for r in rows) for k in ("all", "some", "none")},
            "invalid_citations": sum(len(r["invalid_citations"]) for r in rows),
            "citecheck_sentences": counts,
            "citecheck_unsupported_share": round(counts["unsupported"] / checked, 4) if checked else None,
            "answers_with_unsupported_sentence": sum(r["citecheck"]["any_unsupported"] for r in rows),
            "marked_unsupported": sum(r.get("unsupported_count") or 0 for r in rows),
            "recited": sum(len((r.get("verification") or {}).get("recited", [])) for r in rows),
            "latency_ms_median": {k: _median([(r.get("latency_ms") or {}).get(k) for r in rows])
                                  for k in ("decompose", "answer", "verify", "local")},
            "llm_latency_ms_per_question": _median([sum(v or 0 for k, v in (r.get("latency_ms") or {}).items()
                                                        if k in ("decompose", "answer", "verify")) for r in rows]),
            "cost_usd_per_question": round(sum(r["cost_usd"] or 0 for r in rows) / len(rows), 6) if rows else None,
            **scope_summary(rows), **conflict_summary(rows)}


def conflict_summary(rows: list[dict]) -> dict:
    """conflict_check: skip rate, verified items by relation, drops, cost and latency of its call."""
    import statistics
    from redstring.ask import cost
    cs = [r["conflicts"] for r in rows if r.get("conflicts")]
    if not cs:
        return {}
    items = [x for c in cs for x in c["items"]]
    lat = [(r.get("latency_ms") or {}).get("conflicts") for r in rows]
    lat = [x for x in lat if x]
    spent = sum(cost([(r.get("usage") or {}).get("conflicts")], r["model"]) or 0 for r in rows)
    return {"conflicts": {
        "checked": len(cs), "status": {k: sum(c["status"] == k for c in cs) for k in sorted({c["status"] for c in cs})},
        "skip_reasons": {k: sum(c.get("skip_reason") == k for c in cs)
                         for k in sorted({c.get("skip_reason") for c in cs if c.get("skip_reason")})},
        "skip_rate": round(sum(c["status"] == "skipped" for c in cs) / len(cs), 4),
        "answers_with_items": sum(bool(c["items"]) for c in cs), "items": len(items),
        "relevant_items": sum(x["relevant"] for x in items),
        "by_relation": {k: sum(x["relation"] == k for x in items) for k in
                        ("change_over_time", "plan_vs_outcome", "contradiction")},
        "dropped": {k: sum(c["dropped"][k] for c in cs) for k in ("invalid", "unverified", "same_document",
                                                                  "same_value")},
        "passages_sent_median": statistics.median([len(c["selected"]) for c in cs if c["status"] != "skipped"] or [0]),
        "latency_ms_median": statistics.median(lat) if lat else None,
        "cost_usd_per_question": round(spent / len(rows), 6)}}


def scope_summary(rows: list[dict]) -> dict:
    """scope_check: skip rate, calls, fires and actions, and the list-price cost of its own calls."""
    from redstring.ask import cost
    sc = [r["scope"] for r in rows if r.get("scope")]
    if not sc:
        return {}
    steps = ("scope_tag", "scope_repair", "scope_retag")
    by_step = {k: sum(cost([(r.get("usage") or {}).get(k)], r["model"]) or 0 for r in rows) for k in steps}
    return {"scope": {
        "checked": len(sc), "status": {k: sum(x["status"] == k for x in sc) for k in sorted({x["status"] for x in sc})},
        "skip_reasons": {k: sum(x.get("skip_reason") == k for x in sc) for k in sorted({x.get("skip_reason") for x in sc
                                                                                        if x.get("skip_reason")})},
        "skip_rate": round(sum(x["status"] in ("no_dates", "skipped") for x in sc) / len(sc), 4),
        "tag_calls": sum("scope_tag" in (r.get("usage") or {}) for r in rows),
        "answers_with_violation": sum((x.get("violations_found") or 0) > 0 for x in sc),
        "violations_found": sum(x.get("violations_found") or 0 for x in sc),
        "violations_left": sum(r.get("scope_violations") or 0 for r in rows),
        "repairs_fired": sum(bool((x.get("repair") or {}).get("fired")) for x in sc),
        "repairs_fixed": sum(bool((x.get("repair") or {}).get("fixed")) for x in sc),
        "notes_added": sum(x.get("notes_added") or 0 for x in sc),
        "cost_usd_by_step": {k: round(v, 6) for k, v in by_step.items()},
        "cost_usd_per_question": round(sum(by_step.values()) / len(rows), 6)}}


def _median(xs: list) -> float | None:
    xs = sorted(x for x in xs if x is not None)
    return xs[len(xs) // 2] if len(xs) % 2 else (xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2 if xs else None


# --- Round 2 recorded outputs ---------------------------------------------------------------------------------------

def demojibake(text: str) -> str:
    """The Round 2 runner wrote UTF-8 that PowerShell had decoded as cp437 ('—' -> 'ΓÇö'); undo it line by line."""
    out = []
    for line in text.splitlines():
        try:
            out.append(line.encode("cp437").decode("utf-8"))
        except (UnicodeEncodeError, UnicodeDecodeError):
            out.append(line)
    return "\n".join(out)


def parse_raw(path: Path) -> dict:
    """{question, context parts, answer} of one round2_raw/tNN.txt (`redstring ask --show-context` output)."""
    t = demojibake(path.read_text(encoding="utf-8-sig"))
    question = re.search(r"^QUESTION: (.*)$", t, re.M).group(1).strip()
    ctx = t.split("Context sent:\n", 1)[1]
    ctx, rest = re.split(r"^\(\w+ [^\n]*calls?, \$[\d.]+\)\n", ctx, maxsplit=1, flags=re.M)
    parts = [p.strip("\n") for p in re.split(r"\n\s*\n(?=\[\d+\] )", ctx.strip("\n"))]
    answer = rest.split("\n", 1)[1] if rest.startswith("-" * 10) else rest
    answer = re.split(r"\n\s*Sources:\s*\n", answer)[0].strip()
    return {"question": question, "context": parts, "answer": answer}


def citecheck_round2():
    vocab = names()
    qs = {q["id"]: q for q in load_questions() if q["round"] == 2}
    rows = []
    for i, q in sorted(qs.items()):
        r = parse_raw(RAW_R2 / f"t{i}.txt")
        assert r["question"] == q["question"], f"t{i}: question text differs from questions.json"
        cc = check_answer(r["answer"], r["context"], vocab)
        files = part_files(r["context"])
        rows.append({"id": i, "evidence_score": q["observed"]["rubric"]["evidence"],
                     "human_citation_problem": i in R2_CITATION_PROBLEM,
                     "gold_in_context_recorded": q["observed"]["gold_evidence_in_context"],
                     "gold_in_context_computed": gold_in_context(q["gold_files"], files),
                     "counts": cc["counts"], "unsupported_share": cc["unsupported_share"],
                     "any_unsupported": cc["any_unsupported"], "weak_citations": cc["weak_citations"],
                     "flagged": [{k: s.get(k) for k in ("sentence", "cited", "missing", "weak", "recite")}
                                 for s in cc["sentences"] if s["status"] == "unsupported" or s.get("weak")],
                     "sentences": cc["sentences"]})
    human = [r["human_citation_problem"] for r in rows]

    def agree(flag):
        tp = sum(f and h for f, h in zip(flag, human))
        fp = sum(f and not h for f, h in zip(flag, human))
        fn = sum(h and not f for f, h in zip(flag, human))
        return {"tp": tp, "fp": fp, "fn": fn, "tn": len(rows) - tp - fp - fn,
                "accuracy": round((len(rows) - fp - fn) / len(rows), 3),
                "flagged": [r["id"] for r, f in zip(rows, flag) if f]}

    shares = [r["unsupported_share"] or 0.0 for r in rows]
    out = {"date": datetime.date.today().isoformat(), "code_commit": code_commit(),
           "source": "research/eval_sets/northstar/round2_raw (Groq gpt-oss-120b, recorded Round 2 outputs)",
           "human_label": "citation problem = Round 2 report pattern 1 (Tests 13, 15, 21, 22, also 12)",
           "agreement": {"unsupported_sentence": agree([r["any_unsupported"] for r in rows]),
                         "unsupported_or_weak": agree([r["any_unsupported"] or r["weak_citations"] > 0 for r in rows]),
                         "spearman_unsupported_share_vs_evidence_score":
                             round(spearman(shares, [r["evidence_score"] for r in rows]), 3)},
           "gold_in_context_reproduced": sum(r["gold_in_context_recorded"] == r["gold_in_context_computed"] for r in rows),
           "rows": rows}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / "citecheck_round2.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    for r in rows:
        print(f"t{r['id']} ev={r['evidence_score']} human={'Y' if r['human_citation_problem'] else '-'} "
              f"flag={'Y' if r['any_unsupported'] else '-'} {r['counts']} gold {r['gold_in_context_recorded']}/"
              f"{r['gold_in_context_computed']}")
        for f in r["flagged"]:
            print(f"     {f['cited']} missing {f['missing']} weak {f['weak']} recite {f['recite']} :: {f['sentence'][:100]}")
    print(json.dumps({k: out[k] for k in ("agreement", "gold_in_context_reproduced")}, indent=1))
    print(f"-> {path.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--name", required=True)
    r.add_argument("--provider", default="wandb")
    r.add_argument("--ids", nargs="*")
    r.add_argument("--profile", default="v0.1")
    r.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    r.add_argument("--chunker", default="words-v1")
    r.add_argument("--verify", action="store_true")
    r.add_argument("--questions", help="question file (default: Rounds 1-2)")
    r.add_argument("--corpus", help="document folder (default: the Northstar corpus)")
    sub.add_parser("citecheck-round2")
    c = sub.add_parser("checks")
    c.add_argument("names", nargs="+")
    a = ap.parse_args()
    if a.cmd == "run":
        from redstring.profiles import parse_value
        overrides = {k: parse_value(v) for k, _, v in (kv.partition("=") for kv in a.set)}
        run(a.name, a.provider, a.ids, a.profile, overrides, a.chunker, a.verify, a.questions, a.corpus)
    elif a.cmd == "checks":
        checks_report(a.names)
    else:
        citecheck_round2()


if __name__ == "__main__":
    main()
