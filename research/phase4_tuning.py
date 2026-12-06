"""Phase 4 checks on the 527 tuning questions only (never the frozen 200, never test). W&B gpt-oss-120b, temperature 0,
cached in .redstring/cache.

python -m research.phase4_tuning --decomp    decompose-docs-v1 vs decompose-v2: fact recall, paired bootstrap
                                             -> results/phase4_decomp_docs_v1.json
python -m research.phase4_tuning --answers   free-form answers (answer-cited-v1) through the package: citation
                                             validity and gold-document coverage -> results/phase4_answer_citations.json
"""
import argparse
import datetime
import json
import random
from concurrent.futures import ThreadPoolExecutor

from redstring.answer import PRICE
from redstring.decompose import MODEL, docs_system, decompose
from research.decompose_bench import merged_ranking
from research.entity_retrieval import RESULTS_DIR, Config, packed, score, setup, tuning_ids
from research.evaluate import TOKENIZERS, code_commit

PASS_LOWER = -0.03  # docs-v1 passes if the 95% CI lower bound of (docs-v1 - v2) fact recall is above -3 points
WORKERS = 8


def paired_bootstrap(diffs: list[float], n: int = 2000, seed: int = 0) -> tuple[float, float]:
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(diffs, k=len(diffs))) / len(diffs) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def corpus_prompt(corpus: list[dict]) -> str:
    """The decompose-docs-v1 text the package builds for this corpus (same sources and date range as Searcher)."""
    days = sorted(d["published_at"][:10] for d in corpus)
    return docs_system(sorted({d["source"] for d in corpus}), (days[0], days[-1]))


def usage_cost(us: list[dict]) -> dict:
    p, c = sum(u["prompt_tokens"] for u in us if u), sum(u["completion_tokens"] for u in us if u)
    pin, pout = PRICE[MODEL]
    return {"calls": len(us), "prompt_tokens": p, "completion_tokens": c, "usd": round((p * pin + c * pout) / 1e6, 4)}


def run_decomp():
    questions, url_to_doc, retr = setup()
    from research.data import load_multihop_corpus
    system = corpus_prompt(load_multihop_corpus())
    ids = tuning_ids(questions)
    cfg, count = Config(mode="meta"), TOKENIZERS["o200k_base"]
    prompts = {"v2": {"prompt": "v2"}, "docs-v1": {"prompt": "docs-v1", "system": system}}
    rows = {i: {"id": i, "type": questions[i]["question_type"]} for i in ids}
    usage = {}
    for name, kw in prompts.items():
        with ThreadPoolExecutor(WORKERS) as ex:
            ds = list(ex.map(lambda i: decompose(questions[i]["query"], "wandb", **kw), ids))
        usage[name] = usage_cost([d["usage"] for d in ds if not d["cached"]]) | {"cached": sum(d["cached"] for d in ds)}
        for i, d in zip(ids, ds):
            ranked = merged_ranking(questions[i]["query"], d["subs"], retr, cfg)
            ctx, _ = packed(ranked, retr.chunks, count)
            rows[i][name] = {**score(questions[i], ctx, retr.chunks, url_to_doc), "subs": d["subs"],
                             "parse_ok": d["subs"] is not None}
        print(name, usage[name], flush=True)
    rs = list(rows.values())
    diffs = [r["docs-v1"]["fact_recall"] - r["v2"]["fact_recall"] for r in rs]
    lo, hi = paired_bootstrap(diffs)
    mean = lambda name, m, sub=rs: sum(float(r[name][m]) for r in sub) / len(sub)  # noqa: E731
    by_type = {t: {name: {m: round(mean(name, m, [r for r in rs if r["type"] == t]), 4)
                          for m in ("fact_recall", "doc_recall", "all_docs", "hit")} for name in prompts}
               for t in sorted({r["type"] for r in rs})}
    out = {"phase": 4, "split": "dev", "set": "tuning (527 answerable dev questions, not the frozen 200)",
           "date": datetime.date.today().isoformat(), "code_commit": code_commit(), "base": "meta",
           "metric": "fact recall at 2,000 tokens", "rule": f"pass if 95% paired-bootstrap CI lower bound > {PASS_LOWER}",
           "n": len(rs), "fact_recall": {name: round(mean(name, "fact_recall"), 4) for name in prompts},
           "all": {name: {m: round(mean(name, m), 4) for m in ("doc_recall", "all_docs", "hit")} for name in prompts},
           "diff_mean": round(sum(diffs) / len(diffs), 4), "diff_ci95": [round(lo, 4), round(hi, 4)],
           "higher": sum(d > 0 for d in diffs), "lower": sum(d < 0 for d in diffs),
           "passed": lo > PASS_LOWER, "parse_failures": {n: sum(not r[n]["parse_ok"] for r in rs) for n in prompts},
           "by_type": by_type, "usage": usage, "docs_v1_system": system, "rows": rs}
    (RESULTS_DIR / "phase4_decomp_docs_v1.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("fact_recall", "all", "diff_mean", "diff_ci95", "higher", "lower", "passed",
                                           "parse_failures", "by_type")}, indent=1))


def run_answers():
    import os

    from redstring import Redstring, llm
    from research.data import load_multihop_corpus, load_multihop_questions
    from research.phase4_repro import MD_DIR

    os.environ["REDSTRING_CACHE"] = str(llm.CACHE_DIR)
    questions, corpus = load_multihop_questions(), load_multihop_corpus()
    url_to_doc = {d["url"]: i for i, d in enumerate(corpus)}
    rs = Redstring(MD_DIR)
    rs.searcher()  # build once before the threads
    ids = tuning_ids(questions)
    with ThreadPoolExecutor(WORKERS) as ex:
        answers = list(ex.map(lambda i: rs.ask(questions[i]["query"], provider="wandb"), ids))
    rows = []
    for i, a in zip(ids, answers):
        gold = {url_to_doc[e["url"]] for e in questions[i]["evidence_list"]}
        cited = {int(c.path.split(".")[0]) for c in a.citations}
        n_cited = len(a.citations) + len(a.invalid_citations)
        rows.append({"id": i, "type": questions[i]["question_type"], "answer": a.text, "gold_answer": questions[i]["answer"],
                     "valid_citations": len(a.citations), "invalid_citations": a.invalid_citations,
                     "cited_docs": sorted(cited), "gold_docs": sorted(gold), "cites_gold": bool(cited & gold),
                     "cites_all_gold": gold <= cited, "says_not_answered": "do not answer this" in a.text.lower(),
                     "n_cited": n_cited, "usage": a.usage, "cached": a.cached})
    n = len(rows)
    all_numbers = sum(r["n_cited"] for r in rows)
    by_type = {t: {"n": len(s), "with_valid_citation": round(sum(r["valid_citations"] > 0 for r in s) / len(s), 4),
                   "cites_gold_doc": round(sum(r["cites_gold"] for r in s) / len(s), 4)}
               for t in sorted({r["type"] for r in rows}) for s in [[r for r in rows if r["type"] == t]]}
    out = {"phase": 4, "split": "dev", "set": "tuning (527 answerable dev questions, not the frozen 200)",
           "date": datetime.date.today().isoformat(), "code_commit": code_commit(), "style": "answer",
           "answer_prompt": "answer-cited-v1", "decompose_prompt": "decompose-docs-v1", "n": n,
           "with_valid_citation": round(sum(r["valid_citations"] > 0 for r in rows) / n, 4),
           "invalid_citation_rate": round(sum(len(r["invalid_citations"]) for r in rows) / max(all_numbers, 1), 4),
           "cites_gold_doc": round(sum(r["cites_gold"] for r in rows) / n, 4),
           "cites_all_gold_docs": round(sum(r["cites_all_gold"] for r in rows) / n, 4),
           "says_not_answered": round(sum(r["says_not_answered"] for r in rows) / n, 4),
           "citations_per_answer": round(all_numbers / n, 2), "by_type": by_type,
           "usage": {"answer": usage_cost([r["usage"]["answer"] for r in rows])},  # incl. replies served from cache
           "rows": rows}
    (RESULTS_DIR / "phase4_answer_citations.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--decomp", action="store_true")
    ap.add_argument("--answers", action="store_true")
    a = ap.parse_args()
    if a.decomp:
        run_decomp()
    if a.answers:
        run_answers()


if __name__ == "__main__":
    main()
