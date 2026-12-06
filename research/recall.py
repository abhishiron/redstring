"""Retrieval recall of the vector index on MultiHop-RAG dev, no LLM calls.

python -m research.recall     -> prints a table, writes results/retrieval_recall.json
Per question type and k: share of gold evidence documents retrieved, Hits@k (MultiHop-RAG's own definition:
a query hits if any gold evidence fact, spaces removed, is inside one of the top-k chunks), and the context
tokens (o200k_base) the k chunks would take. Null questions have no evidence, so they are left out.
"""
import json

from redstring import vector
from research.vector_index import VectorIndex
from research.data import load_multihop_corpus, load_multihop_questions, load_split
from research.evaluate import RESULTS_DIR, TOKENIZERS, TYPES, build_context

KS = [4, 8, 12, 16, 20]
PAPER_HITS_AT_10 = 0.747  # MultiHop-RAG paper, best retriever (voyage-02 + bge-reranker-large)
MIN_GAIN = 0.02  # "recall stops improving": next k adds less than 2 points of evidence-doc recall
MAX_CONTEXT_TOKENS = 2000


def _squash(s: str) -> str:
    return s.replace(" ", "").replace("\n", "")


def question_recall(q: dict, chunks: list[dict], url_to_doc: dict[str, int], k: int) -> tuple[float, bool]:
    """(share of gold evidence docs among the top-k chunks, Hits@k) for one question."""
    top = chunks[:k]
    gold_docs = {url_to_doc[e["url"]] for e in q["evidence_list"]}
    doc_recall = len(gold_docs & {c["doc_id"] for c in top}) / len(gold_docs)
    texts = [_squash(c["text"]) for c in top]
    hit = any(_squash(e["fact"]) in t for e in q["evidence_list"] for t in texts)
    return doc_recall, hit


def choose_k(overall: dict[int, dict]) -> tuple[int, str]:
    """Smallest k whose next step adds < MIN_GAIN doc recall, among ks within MAX_CONTEXT_TOKENS; else the largest that fits."""
    ks = [k for k in KS if overall[k]["context_tokens"] <= MAX_CONTEXT_TOKENS]
    for a, b in zip(ks, ks[1:]):
        if overall[b]["doc_recall"] - overall[a]["doc_recall"] < MIN_GAIN:
            return a, "plateau"
    return ks[-1], f"token cap: recall still rising, k={ks[-1]} is the largest k within {MAX_CONTEXT_TOKENS} tokens"


def main():
    questions, corpus = load_multihop_questions(), load_multihop_corpus()
    url_to_doc = {d["url"]: i for i, d in enumerate(corpus)}
    index = VectorIndex(corpus)
    count = TOKENIZERS["o200k_base"]
    acc = {t: {k: [0.0, 0, 0] for k in KS} for t in TYPES if t != "null_query"}  # doc recall sum, hits, tokens sum
    n = {t: 0 for t in acc}
    for i in load_split()["dev"]:
        q = questions[i]
        if q["question_type"] not in acc:
            continue
        n[q["question_type"]] += 1
        chunks = index.search(q["query"], max(KS))
        for k in KS:
            dr, hit = question_recall(q, chunks, url_to_doc, k)
            a = acc[q["question_type"]][k]
            a[0] += dr
            a[1] += hit
            a[2] += count(build_context(chunks[:k], budget=None))
    by_type = {t: {k: {"doc_recall": a[0] / n[t], "hits": a[1] / n[t], "context_tokens": a[2] / n[t]}
                   for k, a in ks.items()} for t, ks in acc.items()}
    total = sum(n.values())
    overall = {k: {m: sum(by_type[t][k][m] * n[t] for t in by_type) / total for m in ("doc_recall", "hits", "context_tokens")}
               for k in KS}
    k, reason = choose_k(overall)
    out = {"split": "dev", "n": n, "embedding_model": vector.MODEL, "chunk_words": vector.CHUNK_WORDS,
           "chunk_overlap": vector.OVERLAP, "tokenizer": "o200k_base", "hits_definition": "MultiHop-RAG retrieval_evaluate.py",
           "paper_hits_at_10": PAPER_HITS_AT_10, "by_type": by_type, "overall": overall,
           "chosen_k": k, "chosen_because": reason, "choice_rule": f"smallest k where next k adds < {MIN_GAIN:.0%} doc recall, context <= {MAX_CONTEXT_TOKENS} tokens"}
    (RESULTS_DIR / "retrieval_recall.json").write_text(json.dumps(out, indent=1), encoding="utf-8")

    print(f"{'type':<18}{'n':>5}{'k':>4}{'doc recall':>12}{'Hits@k':>9}{'ctx tokens':>12}")
    for t, ks in [*by_type.items(), ("ALL non-null", overall)]:
        for kk, m in ks.items():
            print(f"{t:<18}{n.get(t, total):>5}{kk:>4}{m['doc_recall']:>12.1%}{m['hits']:>9.1%}{m['context_tokens']:>12.0f}")
    print(f"\nPaper Hits@10 = {PAPER_HITS_AT_10:.1%} (different chunking and a reranker). Chosen k = {k}: {reason}.")


if __name__ == "__main__":
    main()
