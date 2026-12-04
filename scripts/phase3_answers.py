"""Phase 3 step 2: answer accuracy of hybrid-2000 vs vector-2000 on the frozen 200 (W&B, temperature 0), no LLM calls.

python scripts/phase3_answers.py   -> prints markdown tables, writes results/phase3_answers_hybrid_vs_vector.json
Accuracy with 95% bootstrap CIs overall, per type, answerable (150) and null (50); exact McNemar on the same
subsets; false refusals; tokens and cost; and the four groups of answerable questions by which system had every
gold article in its context (association only: the groups are not randomised).
"""
import json
import sys

from compare_runs import mcnemar_p  # same directory

from redstring.data import load_multihop_corpus
from redstring.evaluate import RESULTS_DIR, TYPES, bootstrap_ci, is_refusal, normalize

FILES = {"vector": RESULTS_DIR / "dev_wandb_vector-2000_t0_n200.json",
         "hybrid": RESULTS_DIR / "dev_wandb_hybrid-2000_t0_n200.json"}


def correct(r) -> bool:
    return r["pred"] is not None and normalize(r["pred"]) == normalize(r["gold"])


def main():
    runs = {k: json.loads(p.read_text(encoding="utf-8")) for k, p in FILES.items()}
    rows = {k: {r["id"]: r for r in d["rows"]} for k, d in runs.items()}
    if rows["vector"].keys() != rows["hybrid"].keys():
        raise SystemExit("Files cover different questions")
    ids = sorted(rows["vector"])
    v, h = rows["vector"], rows["hybrid"]
    subsets = {t: [i for i in ids if v[i]["type"] == t] for t in TYPES}
    subsets["answerable"] = [i for i in ids if v[i]["type"] != "null_query"]
    subsets["all"] = ids

    acc = {}
    for name, sub in subsets.items():
        acc[name] = {"n": len(sub)}
        for k in ("vector", "hybrid"):
            xs = [float(correct(rows[k][i])) for i in sub]
            acc[name][k] = {"acc": sum(xs) / len(xs), "ci": bootstrap_ci(xs)}
        only_h = sum(correct(h[i]) and not correct(v[i]) for i in sub)
        only_v = sum(correct(v[i]) and not correct(h[i]) for i in sub)
        acc[name]["mcnemar"] = {"only_hybrid": only_h, "only_vector": only_v, "p": round(mcnemar_p(only_h, only_v), 4)}
        acc[name]["same_context"] = sum(v[i]["context_docs"] == h[i]["context_docs"] for i in sub)

    ans = subsets["answerable"]
    refusals = {k: sum(rows[k][i]["pred"] is not None and is_refusal(rows[k][i]["pred"]) for i in ans) / len(ans)
                for k in rows}
    usage = {k: d["meta"]["usage"] for k, d in runs.items()}

    corpus = load_multihop_corpus()
    url_to_doc = {d["url"]: i for i, d in enumerate(corpus)}
    from redstring.data import load_multihop_questions
    questions = load_multihop_questions()

    def all_docs(r):
        gold = {url_to_doc[e["url"]] for e in questions[r["id"]]["evidence_list"]}
        return gold <= set(r["context_docs"])

    groups = {"A both": [], "B only hybrid": [], "C only vector": [], "D neither": []}
    for i in ans:
        hv, vv = all_docs(h[i]), all_docs(v[i])
        groups["A both" if hv and vv else "B only hybrid" if hv else "C only vector" if vv else "D neither"].append(i)
    four = {g: {"n": len(sub), **{k: (sum(correct(rows[k][i]) for i in sub) / len(sub) if sub else None) for k in rows},
                "right": {k: sum(correct(rows[k][i]) for i in sub) for k in rows}} for g, sub in groups.items()}

    out = {"split": "dev", "n": len(ids), "llm_calls": 0, "files": {k: str(p) for k, p in FILES.items()},
           "metas": {k: {m: d["meta"].get(m) for m in ("provider", "model", "temperature", "prompt_sha256", "code_commit",
                                                        "retrieval", "usage")} for k, d in runs.items()},
           "accuracy": acc, "false_refusal_rate": refusals, "usage": usage, "four_groups": four,
           "four_groups_note": "association, not causation: which questions retrieve well is not randomised"}
    (RESULTS_DIR / "phase3_answers_hybrid_vs_vector.json").write_text(json.dumps(out, indent=1), encoding="utf-8")

    print("| subset | n | vector-2000 | hybrid-2000 | only vector / only hybrid right | McNemar p | same context articles |")
    print("|---|---|---|---|---|---|---|")
    for name, a in acc.items():
        cell = lambda k: f"{a[k]['acc']:.1%} ({a[k]['ci'][0]:.0%}–{a[k]['ci'][1]:.0%})"
        m = a["mcnemar"]
        print(f"| {name} | {a['n']} | {cell('vector')} | {cell('hybrid')} | {m['only_vector']} / {m['only_hybrid']} | "
              f"{m['p']:.3g} | {a['same_context']} |")
    print(f"\nfalse refusals (answerable): vector {refusals['vector']:.1%}, hybrid {refusals['hybrid']:.1%}")
    for k, u in usage.items():
        print(f"{k}: {u['prompt_tokens']:,} prompt + {u['completion_tokens']:,} completion, context {u['context_tokens']:,}, "
              f"${u['cost_usd']:.4f}, {u['uncached_calls']} uncached calls")
    print("\n| group | n | vector acc | hybrid acc |\n|---|---|---|---|")
    for g, x in four.items():
        f = lambda k: f"{x[k]:.1%} ({x['right'][k]}/{x['n']})" if x["n"] else "—"
        print(f"| {g} | {x['n']} | {f('vector')} | {f('hybrid')} |")


if __name__ == "__main__":
    sys.exit(main())
