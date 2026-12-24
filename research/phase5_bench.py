"""Phase 5 benchmark non-regression (dev split only; never the test split). W&B gpt-oss-120b, temperature 0, cached.

python -m research.phase5_bench index                       sentences-v2 index of data/multihop_md in a second db
python -m research.phase5_bench recall                      527 tuning questions, retrieval only: fact recall in the
                                                            packed context for {words-v1, sentences-v2} x {rank,
                                                            by_document} (decompose-docs-v1, no recency)
python -m research.phase5_bench label --name N --profile P --chunker C
                                                            frozen 200 in label mode (frozen decompose v2) vs the
                                                            Phase 4 reproduction: accuracy, McNemar, paired bootstrap
python -m research.phase5_bench answers --profile P --chunker C
                                                            527 tuning questions, free-form answers: citation validity,
                                                            gold-document coverage, citation check before/after repair
Pass rule (label): 95% paired-bootstrap lower bound of (new - v0.1) accuracy above -3 points; McNemar reported beside it.
"""
import argparse
import datetime
import json
import os
from concurrent.futures import ThreadPoolExecutor
from math import comb
from pathlib import Path

from redstring.profiles import LABEL_KEYS
from research.entity_retrieval import _squash, tuning_ids
from research.evaluate import code_commit, sample_dev
from research.phase4_repro import MD_DIR
from research.phase4_tuning import WORKERS, paired_bootstrap, usage_cost

RESULTS = Path("results/phase5")
REPRO = Path("results/phase4_repro.json")
TOLERANCE = -0.03


def db_for(chunker: str) -> Path:
    return MD_DIR / ".redstring" / ("redstring.db" if chunker == "words-v1" else f"redstring-{chunker}.db")


def mcnemar_p(b: int, c: int) -> float:
    """Exact two-sided McNemar (same as scripts/compare_runs.py)."""
    n = b + c
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0


def _rs(chunker: str):
    from redstring import Redstring, llm
    os.environ["REDSTRING_CACHE"] = str(llm.CACHE_DIR)
    rs = Redstring(MD_DIR, db=db_for(chunker), chunker=chunker)
    rs.searcher()  # build once before threads
    return rs


def _save(name: str, out: dict):
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"{name}.json"
    path.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))
    print(f"-> {path}")


def cmd_index():
    from redstring import Redstring
    rs = Redstring(MD_DIR, db=db_for("sentences-v2"), chunker="sentences-v2")
    r = rs.index(progress=lambda d, n: print(f"\r  embedded {d:,}/{n:,}", end="", flush=True))
    print(f"\n{r.chunker}: {r.chunks} chunks, {len(r.added)} added, {r.unchanged} unchanged")


def cmd_recall():
    from redstring import llm
    from redstring.ask import retrieve
    from redstring.profiles import settings
    from research.data import load_multihop_corpus, load_multihop_questions
    questions, corpus = load_multihop_questions(), load_multihop_corpus()
    url_to_doc = {d["url"]: i for i, d in enumerate(corpus)}
    ids = tuning_ids(questions)
    configs = [(c, o) for c in ("words-v1", "sentences-v2") for o in ("rank", "by_document")]
    per: dict[str, list] = {}
    for chunker, order in configs:
        rs = _rs(chunker)
        s = settings("v0.1", context_order=order)

        def one(i):
            r = retrieve(rs.searcher(), questions[i]["query"], "wandb", llm.resolve("wandb", None)[1], "answer", 2000,
                         s, cache_dir=rs.cache_dir)
            texts = [_squash(p) for p in r["parts"]]
            facts = [any(_squash(e["fact"]) in t for t in texts) for e in questions[i]["evidence_list"]]
            gold = {url_to_doc[e["url"]] for e in questions[i]["evidence_list"]}
            got = {int(p["path"].split(".")[0]) for p in r["passages"]}
            return {"id": i, "fact_recall": sum(facts) / len(facts), "doc_recall": len(gold & got) / len(gold),
                    "passages": len(r["parts"])}
        with ThreadPoolExecutor(WORKERS) as ex:
            per[f"{chunker}/{order}"] = list(ex.map(one, ids))
        print(chunker, order, round(sum(x["fact_recall"] for x in per[f"{chunker}/{order}"]) / len(ids), 4))
    base = per["words-v1/rank"]
    summary = {}
    for k, rows in per.items():
        diffs = [a["fact_recall"] - b["fact_recall"] for a, b in zip(rows, base, strict=True)]
        lo, hi = paired_bootstrap(diffs)
        summary[k] = {"fact_recall": round(sum(r["fact_recall"] for r in rows) / len(rows), 4),
                      "doc_recall": round(sum(r["doc_recall"] for r in rows) / len(rows), 4),
                      "passages_mean": round(sum(r["passages"] for r in rows) / len(rows), 2),
                      "vs_words_rank": {"diff": round(sum(diffs) / len(diffs), 4), "ci95": [round(lo, 4), round(hi, 4)]}}
    _save("tuning_fact_recall", {"date": datetime.date.today().isoformat(), "code_commit": code_commit(),
                                 "set": "527 tuning (answerable dev, not the frozen 200)", "n": len(ids),
                                 "decompose_prompt": "decompose-docs-v1", "recency_boost": 0, "budget": 2000,
                                 "summary": summary, "rows": per})


def cmd_label(name: str, profile: str, chunker: str, overrides: dict, provider: str = "wandb",
              model: str | None = None):
    from redstring.answer import normalize, parse_answer
    from research.data import load_multihop_questions
    questions = load_multihop_questions()
    ref = {r["id"]: r for r in json.loads(REPRO.read_text(encoding="utf-8"))["rows"]}
    rs = _rs(chunker)
    ids = sample_dev(questions, 50)  # the frozen 200 (dev)

    def one(i):
        a = rs.ask(questions[i]["query"], style="label", provider=provider, model=model, decompose_prompt="v2",
                   profile=profile, **overrides)
        pred = parse_answer(a.text)
        return {"id": i, "type": questions[i]["question_type"], "gold": questions[i]["answer"], "pred": pred,
                "correct": pred is not None and normalize(pred) == normalize(questions[i]["answer"]),
                "ref_correct": ref[i]["correct"], "same_label_as_ref": pred == ref[i].get("pred"),
                "context_docs": [int(c.path.split(".")[0]) for c in a.citations], "cached": a.cached,
                "settings": a.settings, "usage": a.usage, "cost_usd": a.cost_usd}
    with ThreadPoolExecutor(WORKERS) as ex:
        rows = list(ex.map(one, ids))
    n = len(rows)
    b = sum(r["ref_correct"] and not r["correct"] for r in rows)  # lost
    c = sum(r["correct"] and not r["ref_correct"] for r in rows)  # gained
    diffs = [int(r["correct"]) - int(r["ref_correct"]) for r in rows]
    lo, hi = paired_bootstrap(diffs)
    s0 = rows[0]["settings"]
    out = {"date": datetime.date.today().isoformat(), "code_commit": code_commit(), "split": "dev",
           "set": "frozen 200", "name": name, "profile": profile, "chunker": chunker, "overrides": overrides,
           "provider": provider, "model": model,
           "base_url": os.environ.get("REDSTRING_BASE_URL") if provider == "custom" else None,
           "label_mode_settings": {"chunker": chunker, **{k: s0[k] for k in LABEL_KEYS},
                                   "decompose_prompt_used": "v2 (frozen benchmark prompt; overrides the profile's)",
                                   "recency_fired": sum(bool(r["settings"]["recency_applied"]) for r in rows),
                                   "not_used_in_label_mode": ["answer_prompt", "evidence_first", "temporal_note",
                                                              "verify_citations", "verify_llm"]},
           "accuracy": round(sum(r["correct"] for r in rows) / n, 4),
           "reference_accuracy": round(sum(r["ref_correct"] for r in rows) / n, 4),
           "diff": round(sum(diffs) / n, 4), "bootstrap_ci95": [round(lo, 4), round(hi, 4)],
           "mcnemar": {"lost": b, "gained": c, "p": round(mcnemar_p(b, c), 4)},
           "passed": lo > TOLERANCE, "same_label_as_ref": sum(r["same_label_as_ref"] for r in rows),
           "new_answers": sum(not r["cached"] for r in rows),
           "usage": usage_cost([r["usage"]["answer"] for r in rows] + [r["usage"]["decompose"] for r in rows]),
           "rows": rows}
    _save(f"label_{name}", out)


def scope_summary(rows):
    from research.northstar import scope_summary as f
    return f(rows)


def conflict_summary(rows):
    from research.northstar import conflict_summary as f
    return f(rows)


def cmd_answers(profile: str, chunker: str, overrides: dict, name: str):
    from research.data import load_multihop_corpus, load_multihop_questions
    questions, corpus = load_multihop_questions(), load_multihop_corpus()
    url_to_doc = {d["url"]: i for i, d in enumerate(corpus)}
    rs = _rs(chunker)
    ids = tuning_ids(questions)
    with ThreadPoolExecutor(WORKERS) as ex:
        answers = list(ex.map(lambda i: rs.ask(questions[i]["query"], provider="wandb", profile=profile, **overrides),
                              ids))
    from redstring.verify import check_answer
    rows = []
    for i, a in zip(ids, answers):
        gold = {url_to_doc[e["url"]] for e in questions[i]["evidence_list"]}
        cited = {int(c.path.split(".")[0]) for c in a.citations}
        after = check_answer(a.text, a.context, rs.searcher().names())["counts"]
        before = (a.verification or {}).get("counts") or after  # verify_citations off: nothing was repaired
        rows.append({"id": i, "type": questions[i]["question_type"], "answer": a.text,
                     "gold_answer": questions[i]["answer"], "valid_citations": len(a.citations),
                     "invalid_citations": a.invalid_citations, "cited_docs": sorted(cited), "gold_docs": sorted(gold),
                     "cites_gold": bool(cited & gold), "cites_all_gold": gold <= cited,
                     "says_not_answered": "do not answer this" in a.text.lower(), "check_before": before,
                     "check_after": after, "marked": a.unsupported_count,
                     "recited": len((a.verification or {}).get("recited", [])), "usage": a.usage,
                     "latency_ms": a.latency_ms, "cost_usd": a.cost_usd, "cached": a.cached,
                     "latest_flag": a.settings["latest_flag"], "recency_applied": a.settings["recency_applied"],
                     "guard": a.guard, "uncited": a.uncited, "model": a.model, "scope": getattr(a, "scope", None),  # removed in 0.5.0
                     "scope_violations": getattr(a, "scope_violations", 0), "conflicts": getattr(a, "conflicts", None)})
    n = len(rows)

    def tot(key, k):
        return sum(r[key][k] for r in rows)

    out = {"date": datetime.date.today().isoformat(), "code_commit": code_commit(), "split": "dev",
           "set": "527 tuning", "profile": profile, "chunker": chunker, "overrides": overrides, "n": n,
           "with_valid_citation": round(sum(r["valid_citations"] > 0 for r in rows) / n, 4),
           "invalid_citations": sum(len(r["invalid_citations"]) for r in rows),
           "cites_gold_doc": round(sum(r["cites_gold"] for r in rows) / n, 4),
           "cites_all_gold_docs": round(sum(r["cites_all_gold"] for r in rows) / n, 4),
           "says_not_answered": round(sum(r["says_not_answered"] for r in rows) / n, 4),
           "check_before": {k: tot("check_before", k) for k in ("supported", "unsupported", "unchecked", "uncited")},
           "check_after": {k: tot("check_after", k) for k in ("supported", "unsupported", "unchecked", "uncited")},
           "marked_unsupported": sum(r["marked"] for r in rows), "recited": sum(r["recited"] for r in rows),
           "answers_with_mark": sum(r["marked"] > 0 for r in rows),
           "latest_flag": sum(r["latest_flag"] for r in rows), "recency_applied": sum(bool(r["recency_applied"]) for r in rows),
           "new_answers": sum(not r["cached"] for r in rows),
           "guard_fired": sum(bool(r["guard"]) for r in rows),
           "guard_fixed": sum(bool(r["guard"] and r["guard"]["cited_after"]) for r in rows),
           "uncited": sum(r["uncited"] for r in rows),
           "cost_usd_per_question": round(sum(r["cost_usd"] or 0 for r in rows) / n, 6),
           **scope_summary(rows), **conflict_summary(rows), "rows": rows}
    _save(f"answers_{name}", out)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("index")
    sub.add_parser("recall")
    for c in ("label", "answers"):
        p = sub.add_parser(c)
        p.add_argument("--name", required=True)
        p.add_argument("--profile", default="v0.2")
        p.add_argument("--chunker", default="words-v1")
        p.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    sub.choices["label"].add_argument("--provider", default="wandb", help="custom = REDSTRING_BASE_URL (HF router)")
    sub.choices["label"].add_argument("--model", help="e.g. openai/gpt-oss-120b:amazon-bedrock")
    a = ap.parse_args()
    if a.cmd == "index":
        cmd_index()
    elif a.cmd == "recall":
        cmd_recall()
    else:
        from redstring.profiles import parse_value
        ov = {k: parse_value(v) for k, _, v in (kv.partition("=") for kv in a.set)}
        (cmd_label(a.name, a.profile, a.chunker, ov, a.provider, a.model) if a.cmd == "label"
         else cmd_answers(a.profile, a.chunker, ov, a.name))


if __name__ == "__main__":
    main()
