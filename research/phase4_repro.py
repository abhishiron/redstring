"""Phase 4: reproduce the frozen-200 Phase 3 result (decomp v2 + meta, 84.0%) through the public Redstring API."""
from pathlib import Path

import yaml


def export_markdown(corpus: list[dict], folder: Path) -> list[Path]:
    """One NNNN.md per article in corpus order: YAML front matter (title, source, date = the original published_at
    string), then the body verbatim. Bytes are written as is, so no newline translation on Windows."""
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for i, d in enumerate(corpus):
        front = yaml.safe_dump({"title": d["title"], "source": d["source"], "date": d["published_at"]},
                               allow_unicode=True, sort_keys=False, width=10**9)
        path = folder / f"{i:04d}.md"
        path.write_bytes(f"---\n{front}---\n{d['body']}".encode("utf-8"))
        out.append(path)
    return out


MD_DIR = Path("data/multihop_md")
REF_FILE = Path("results/dev_wandb_decomp2-2000_t0_n200.json")
OUT_FILE = Path("results/phase4_repro.json")


def main():
    """Export, index through the package, then ask the frozen 200 (dev only) in label mode from the Phase 3 cache.
    Cache-only: a miss is recorded, never sent to the API. No key needed."""
    import datetime
    import json
    import os
    import time

    import numpy as np

    from redstring import Redstring, llm, vector
    from redstring.answer import normalize, parse_answer
    from research.data import load_multihop_corpus, load_multihop_questions
    from research.evaluate import code_commit, sample_dev
    from research.vector_index import VectorIndex

    os.environ["REDSTRING_CACHE_ONLY"] = "1"
    os.environ["REDSTRING_CACHE"] = str(llm.CACHE_DIR)  # the Phase 3 replies
    corpus, questions = load_multihop_corpus(), load_multihop_questions()
    export_markdown(corpus, MD_DIR)
    rs = Redstring(MD_DIR)
    t = time.perf_counter()
    report = rs.index(progress=lambda d, n: print(f"\r  embedded {d:,}/{n:,}", end="", flush=True))
    index_s = round(time.perf_counter() - t, 1)
    print(f"\nindex: {index_s}s, {report.chunks} chunks, skipped {report.skipped}, warnings {report.warnings[:5]}")

    # 1. the store holds the Phase 1-3 chunks and metadata
    chunks, vecs = rs.store().index()
    ref_chunks = vector.chunk(corpus)
    field_diffs = [i for i, d in enumerate(rs.documents())
                   if (d["title"], d["source"], d["date"]) != (corpus[i]["title"], corpus[i]["source"], corpus[i]["published_at"])]
    text_diffs = sum(a["text"] != b["text"] for a, b in zip(chunks, ref_chunks)) + abs(len(chunks) - len(ref_chunks))
    ref_vecs = VectorIndex(corpus).vecs  # the Phase 1-3 embeddings (.redstring/index cache)
    vec_diff = float(np.abs(vecs - ref_vecs).max()) if vecs.shape == ref_vecs.shape else None
    t = time.perf_counter()
    for q in ("test query one", "another question about markets", "who won the game"):
        np.argsort(-(vecs @ vector.embed_query(q)))
    search_ms = round((time.perf_counter() - t) / 3 * 1000, 1)

    # 2. the frozen 200 through the public API
    ref = {r["id"]: r for r in json.loads(REF_FILE.read_text(encoding="utf-8"))["rows"]}
    rows = []
    for i in sample_dev(questions, 50):  # dev split only
        q = questions[i]
        row = {"id": i, "type": q["question_type"], "gold": q["answer"]}
        try:
            a = rs.ask(q["query"], style="label", provider="wandb", decompose_prompt="v2")
        except llm.CacheMiss as e:
            rows.append({**row, "cache_miss": str(e)})
            continue
        docs = [int(c.path.split(".")[0]) for c in a.citations]
        pred = parse_answer(a.text)
        rows.append({**row, "pred": pred, "cached": a.cached, "context_docs": docs,
                     "same_context": docs == ref[i]["context_docs"], "same_label": pred == ref[i]["pred"],
                     "correct": pred is not None and normalize(pred) == normalize(q["answer"])})
    ok = [r for r in rows if "cache_miss" not in r]
    summary = {"questions": len(rows), "cache_misses": [r["id"] for r in rows if "cache_miss" in r],
               "all_cached": sum(r["cached"] for r in ok), "same_context": sum(r["same_context"] for r in ok),
               "same_label": sum(r["same_label"] for r in ok), "correct": sum(r["correct"] for r in ok),
               "accuracy": round(sum(r["correct"] for r in ok) / len(rows), 4)}
    summary["passed"] = (not summary["cache_misses"] and summary["same_context"] == summary["same_label"] == len(rows)
                         and summary["all_cached"] == len(rows))
    out = {"phase": 4, "split": "dev", "date": datetime.date.today().isoformat(), "code_commit": code_commit(),
           "reference": str(REF_FILE), "summary": summary,
           "index": {"documents": len(rs.documents()), "chunks": len(chunks), "index_seconds": index_s,
                     "db_bytes": rs.db_path.stat().st_size, "vector_bytes": int(vecs.nbytes),
                     "search_ms_per_query": search_ms, "chunk_text_diffs": text_diffs,
                     "metadata_diffs": field_diffs, "max_abs_embedding_diff_vs_phase3": vec_diff},
           "rows": rows}
    OUT_FILE.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({"summary": summary, "index": out["index"]}, indent=1))


if __name__ == "__main__":
    main()
