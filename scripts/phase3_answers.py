"""Phase 3: paired answer accuracy of two runs on the frozen 200 (W&B, temperature 0), no LLM calls.

python scripts/phase3_answers.py vector hybrid   -> markdown tables, results/phase3_answers_hybrid_vs_vector.json
python scripts/phase3_answers.py hybrid meta     -> results/phase3_answers_meta_vs_hybrid.json
A is the baseline, B the challenger. Accuracy with 95% bootstrap CIs overall, per type, answerable (150) and null
(50); exact McNemar on the same subsets; false refusals; tokens and cost (answer + retrieval-side LLM calls); and
the four groups of answerable questions by which run had every gold article in its context (association only:
the groups are not randomised).
"""
import json
import sys

from compare_runs import mcnemar_p  # same directory

from redstring.data import load_multihop_corpus, load_multihop_questions
from redstring.evaluate import RESULTS_DIR, TYPES, bootstrap_ci, is_refusal, normalize


def result_file(mode: str):
    return RESULTS_DIR / f"dev_wandb_{mode}-2000_t0_n200.json"


def correct(r) -> bool:
    return r["pred"] is not None and normalize(r["pred"]) == normalize(r["gold"])


def main(a: str = "vector", b: str = "hybrid"):
    files = {a: result_file(a), b: result_file(b)}
    runs = {k: json.loads(p.read_text(encoding="utf-8")) for k, p in files.items()}
    rows = {k: {r["id"]: r for r in d["rows"]} for k, d in runs.items()}
    if rows[a].keys() != rows[b].keys():
        raise SystemExit("Files cover different questions")
    ids = sorted(rows[a])
    ra, rb = rows[a], rows[b]
    subsets = {t: [i for i in ids if ra[i]["type"] == t] for t in TYPES}
    subsets["answerable"] = [i for i in ids if ra[i]["type"] != "null_query"]
    subsets["all"] = ids

    acc = {}
    for name, sub in subsets.items():
        acc[name] = {"n": len(sub)}
        for k in (a, b):
            xs = [float(correct(rows[k][i])) for i in sub]
            acc[name][k] = {"acc": sum(xs) / len(xs), "ci": bootstrap_ci(xs)}
        only_b = sum(correct(rb[i]) and not correct(ra[i]) for i in sub)
        only_a = sum(correct(ra[i]) and not correct(rb[i]) for i in sub)
        acc[name]["mcnemar"] = {f"only_{a}": only_a, f"only_{b}": only_b, "p": round(mcnemar_p(only_a, only_b), 4)}
        acc[name]["same_context"] = sum(ra[i]["context_docs"] == rb[i]["context_docs"] for i in sub)

    ans = subsets["answerable"]
    refusals = {k: sum(rows[k][i]["pred"] is not None and is_refusal(rows[k][i]["pred"]) for i in ans) / len(ans)
                for k in rows}
    usage = {k: d["meta"]["usage"] for k, d in runs.items()}

    url_to_doc = {d["url"]: i for i, d in enumerate(load_multihop_corpus())}
    questions = load_multihop_questions()

    def all_docs(r):
        gold = {url_to_doc[e["url"]] for e in questions[r["id"]]["evidence_list"]}
        return gold <= set(r["context_docs"])

    names = ["A both", f"B only {b}", f"C only {a}", "D neither"]
    groups = {g: [] for g in names}
    for i in ans:
        hb, ha = all_docs(rb[i]), all_docs(ra[i])
        groups[names[0] if hb and ha else names[1] if hb else names[2] if ha else names[3]].append(i)
    four = {g: {"n": len(sub), **{k: (sum(correct(rows[k][i]) for i in sub) / len(sub) if sub else None) for k in rows},
                "right": {k: sum(correct(rows[k][i]) for i in sub) for k in rows}} for g, sub in groups.items()}

    out = {"split": "dev", "n": len(ids), "llm_calls": 0, "files": {k: str(p) for k, p in files.items()},
           "metas": {k: {m: d["meta"].get(m) for m in ("provider", "model", "temperature", "prompt_sha256", "code_commit",
                                                        "retrieval", "usage")} for k, d in runs.items()},
           "accuracy": acc, "false_refusal_rate": refusals, "usage": usage, "four_groups": four,
           "four_groups_note": "association, not causation: which questions retrieve well is not randomised"}
    (RESULTS_DIR / f"phase3_answers_{b}_vs_{a}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")

    print(f"| subset | n | {a}-2000 | {b}-2000 | right only {a} / only {b} | McNemar p | same context articles |")
    print("|---|---|---|---|---|---|---|")
    for name, x in acc.items():
        cell = lambda k: f"{x[k]['acc']:.1%} ({x[k]['ci'][0]:.0%}–{x[k]['ci'][1]:.0%})"
        m = x["mcnemar"]
        print(f"| {name} | {x['n']} | {cell(a)} | {cell(b)} | {m[f'only_{a}']} / {m[f'only_{b}']} | "
              f"{m['p']:.3g} | {x['same_context']} |")
    print(f"\nfalse refusals (answerable): {a} {refusals[a]:.1%}, {b} {refusals[b]:.1%}")
    for k, u in usage.items():
        print(f"{k}: answer {u['prompt_tokens']:,} + {u['completion_tokens']:,} tokens ${u['cost_usd']:.4f}; "
              f"retrieval LLM {u.get('retrieval_prompt_tokens', 0):,} + {u.get('retrieval_completion_tokens', 0):,} "
              f"${u.get('retrieval_cost_usd', 0):.4f}; context {u['context_tokens']:,}; "
              f"{u['uncached_calls']} uncached answer calls")
    print(f"\n| group | n | {a} acc | {b} acc |\n|---|---|---|---|")
    for g, x in four.items():
        f = lambda k: f"{x[k]:.1%} ({x['right'][k]}/{x['n']})" if x["n"] else "—"
        print(f"| {g} | {x['n']} | {f(a)} | {f(b)} |")


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
