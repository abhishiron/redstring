"""v0.5.0 gate before any LLM call (docs/v0.5.0_design.md A6): research/bm25_check.py's measurement, run through the
package instead of the script's own BM25: the data/multihop_md index (words-v1, schema 3, FTS5 keyword index),
Searcher.ranking and retrieval.fuse. Same 527 dev tuning questions, same plans (results/phase4_decomp_docs_v1.json),
same 2,000-token packing and scoring. No LLM calls.

Pre-set rule: Redstring + hybrid fact recall >= 59.7 (the check's 60.7 minus 1 point). Below: stop, no LLM run.
python -m research.bm25_gate   -> results/bm25_gate.json
"""
import json
import sys

import numpy as np

from redstring import Redstring
from redstring.answer import TOKENIZERS, pack as label_pack
from research.data import load_multihop_corpus, load_multihop_questions, load_split
from research.entity_retrieval import packed, score, tuning_ids
from research.phase4_repro import MD_DIR

GATE = 0.597
BASE, MAIN = "Redstring (plan + source/date)", "Redstring + hybrid"


def main() -> int:
    qs, corpus = load_multihop_questions(), load_multihop_corpus()
    u = {d["url"]: i for i, d in enumerate(corpus)}
    ids = tuning_ids(qs)
    assert len(ids) == 527 and not set(ids) & set(load_split()["test"])
    rs = Redstring(MD_DIR)  # writable open: an older index is upgraded to schema 3 here
    s = rs.searcher()
    assert rs.store().fts and s.keyword is not None, "no keyword index: the gate must not fall back to vector"
    # the check's chunk format for packing and scoring: corpus index as doc_id, publish date as published_at
    ch = [{**c, "doc_id": int(c["path"].split(".")[0]), "published_at": c["date"] or ""} for c in s.chunks]
    pack = lambda cs, b: label_pack([ch[c["_i"]] for c in cs], b)  # noqa: E731
    for i, c in enumerate(s.chunks):
        c["_i"] = i
    plans = {r["id"]: r["docs-v1"]["subs"] for r in
             json.load(open("results/phase4_decomp_docs_v1.json", encoding="utf-8"))["rows"]}
    count = TOKENIZERS["o200k_base"]
    res: dict[str, dict] = {}
    for n, i in enumerate(ids):
        q, subs = qs[i]["query"], plans[i]
        v, b = s.by_vec(q), s.by_kw(q)
        runs = {"vector": v, "BM25 (FTS5, top 200)": b, "hybrid, no plan": s.order(q, True, v),
                BASE: s.ranking(q, subs, 2000, pack), MAIN: s.ranking(q, subs, 2000, pack, hybrid=True),
                "HYBS: hybrid + question sources, no plan": s.ranking(q, None, 2000, pack, hybrid=True)}
        for k, r in runs.items():
            res.setdefault(k, {})[i] = score(qs[i], packed(r, ch, count)[0], ch, u)
        if n % 100 == 0:
            print(n, flush=True)
    check = json.load(open("results/bm25_check.json", encoding="utf-8"))
    ref = {"vector": "vector (your baseline)", "BM25 (FTS5, top 200)": "BM25", "hybrid, no plan": "hybrid BM25+vector",
           BASE: "plan + source/date (Redstring)", MAIN: "plan + source/date + hybrid",
           "HYBS: hybrid + question sources, no plan": "HYBS: hybrid + question sources, no plan"}
    rng = np.random.default_rng(0)
    summary = {}
    for k, r in res.items():
        fr = float(np.mean([r[i]["fact_recall"] for i in ids]))
        d = np.array([r[i]["fact_recall"] - res[BASE][i]["fact_recall"] for i in ids])
        bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(5000)]
        summary[k] = {"fact_recall": round(fr, 4), "all_docs": round(float(np.mean([r[i]["all_docs"] for i in ids])), 4),
                      "check_script": round(float(np.mean([check[ref[k]][str(i)]["fact_recall"] for i in ids])), 4),
                      "vs_redstring": [round(float(d.mean()), 4), [round(float(x), 4) for x in np.percentile(bs, [2.5, 97.5])]]}
        print(f"{k:44} {100 * fr:5.1f}  (check script {100 * summary[k]['check_script']:5.1f})  vs Redstring "
              f"{100 * d.mean():+.1f} [{100 * np.percentile(bs, 2.5):+.1f}, {100 * np.percentile(bs, 97.5):+.1f}]")
    passed = summary[MAIN]["fact_recall"] >= GATE
    out = {"gate": {"rule": f"{MAIN} fact recall >= {GATE}", "value": summary[MAIN]["fact_recall"], "passed": passed},
           "n": len(ids), "chunks": len(ch), "summary": summary,
           "rows": {k: {str(i): x for i, x in r.items()} for k, r in res.items()}}
    json.dump(out, open("results/bm25_gate.json", "w", encoding="utf-8"))
    print("GATE", "PASSED" if passed else "FAILED", summary[MAIN]["fact_recall"])
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
