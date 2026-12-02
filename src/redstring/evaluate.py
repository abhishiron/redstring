"""Phase 1 baseline harness: closed-book and vector-RAG answers on MultiHop-RAG dev, scored per question type.

python -m redstring.evaluate --per-type 50          # fixed stratified dev sample, both modes
python -m redstring.evaluate --per-type 0           # whole dev set (needs ~2 days of Groq free quota)
Every LLM reply is cached, so an interrupted run (rate limit, daily cap) resumes where it stopped.
"""
import argparse
import json
import random
import re
import string
from collections import Counter
from pathlib import Path

from redstring.data import load_multihop_corpus, load_multihop_questions, load_split
from redstring.llm import complete

PROMPT_VERSION = "baseline-v1"
REFUSAL = "Insufficient information."
TYPES = ["comparison_query", "inference_query", "temporal_query", "null_query"]
RESULTS_DIR = Path("results")

SYSTEM = (
    "Answer the question with a short answer only: a name, a short phrase, or Yes/No for yes-no questions. "
    f'If the question cannot be answered reliably, reply exactly "{REFUSAL}"'
)
_SYNONYMS = {"true": "yes", "agree": "yes", "agreement": "yes", "align": "yes", "aligned": "yes",
             "consistent": "yes", "false": "no", "disagree": "no", "inconsistent": "no"}


def normalize(text: str) -> str:
    """Lowercase, drop punctuation, articles and extra spaces; map yes/no synonyms the gold labels use."""
    text = "".join(ch for ch in text.lower() if ch not in string.punctuation)
    text = " ".join(w for w in text.split() if w not in ("a", "an", "the"))
    return _SYNONYMS.get(text, text)


def is_refusal(text: str) -> bool:
    return normalize(text) == normalize(REFUSAL)


def bootstrap_ci(xs: list[float], n: int = 2000, seed: int = 0) -> tuple[float, float]:
    """95% percentile bootstrap interval of the mean."""
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(xs, k=len(xs))) / len(xs) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def sample_dev(questions: list[dict], per_type: int, seed: int = 0) -> list[int]:
    """Fixed per-type sample of the dev split (0 = all). Same seed -> same, nested samples across runs."""
    by_type: dict[str, list[int]] = {}
    for i in load_split()["dev"]:
        by_type.setdefault(questions[i]["question_type"], []).append(i)
    rng = random.Random(seed)
    out = []
    for t in TYPES:
        idx = by_type[t][:]
        rng.shuffle(idx)
        out += idx[:per_type] if per_type else idx
    return out


def _context(chunks: list[dict]) -> str:
    return "\n\n".join(f"[{n}] Source: {c['source']} | Published: {c['published_at'][:10]} | Title: {c['title']}\n{c['text']}"
                       for n, c in enumerate(chunks, 1))


def answer(mode: str, query: str, index=None, k: int = 5) -> dict:
    user = query if mode == "closed_book" else f"Context:\n{_context(index.search(query, k))}\n\nQuestion: {query}"
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
    return complete("answer", msgs, prompt_version=f"{PROMPT_VERSION}-{mode}", evaluation=True, reasoning_effort="low")


def score(rows: list[dict]) -> dict:
    """rows: {type, gold, pred, tokens}. Per-type accuracy with CI, majority baseline, refusals, tokens."""
    out = {}
    for t in TYPES:
        rs = [r for r in rows if r["type"] == t]
        if not rs:
            continue
        hits = [float(normalize(r["pred"]) == normalize(r["gold"])) for r in rs]
        majority = Counter(normalize(r["gold"]) for r in rs).most_common(1)[0][0]
        out[t] = {"n": len(rs), "acc": sum(hits) / len(rs), "ci": bootstrap_ci(hits),
                  "majority": sum(normalize(r["gold"]) == majority for r in rs) / len(rs)}
    answerable = [r for r in rows if r["type"] != "null_query"]
    out["false_refusal_rate"] = sum(is_refusal(r["pred"]) for r in answerable) / max(len(answerable), 1)
    out["tokens_per_question"] = sum(r["tokens"] for r in rows) / len(rows)
    return out


def run(mode: str, ids: list[int], questions: list[dict], index=None) -> list[dict]:
    rows = []
    for n, i in enumerate(ids, 1):
        q = questions[i]
        r = answer(mode, q["query"], index)
        rows.append({"id": i, "type": q["question_type"], "gold": q["answer"], "pred": (r["text"] or "").strip(),
                     "tokens": (r["usage"] or {}).get("total_tokens", 0), "model": r["model"]})
        if n % 25 == 0:
            print(f"  {mode}: {n}/{len(ids)}", flush=True)
    return rows


def print_table(scores: dict[str, dict]):
    modes = list(scores)
    print(f"\n{'type':<18}{'n':>5}{'majority':>10}" + "".join(f"{m:>26}" for m in modes))
    for t in TYPES:
        first = scores[modes[0]].get(t)
        if not first:
            continue
        cells = "".join(f"{s[t]['acc']:>9.1%} [{s[t]['ci'][0]:.1%}, {s[t]['ci'][1]:.1%}]".rjust(26) for s in scores.values())
        print(f"{t:<18}{first['n']:>5}{first['majority']:>10.1%}{cells}")
    print(f"{'false refusals':<33}" + "".join(f"{s['false_refusal_rate']:>26.1%}" for s in scores.values()))
    print(f"{'tokens / question':<33}" + "".join(f"{s['tokens_per_question']:>26.0f}" for s in scores.values()))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--modes", nargs="+", default=["closed_book", "vector"], choices=["closed_book", "vector"])
    p.add_argument("--per-type", type=int, default=50)
    args = p.parse_args()

    questions = load_multihop_questions()
    ids = sample_dev(questions, args.per_type)
    index = None
    if "vector" in args.modes:
        from redstring.vector import VectorIndex  # heavy import, only when needed
        index = VectorIndex(load_multihop_corpus())
    scores = {}
    RESULTS_DIR.mkdir(exist_ok=True)
    for mode in args.modes:
        rows = run(mode, ids, questions, index)
        (RESULTS_DIR / f"dev_{mode}_n{len(ids)}.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
        scores[mode] = score(rows)
    print_table(scores)


if __name__ == "__main__":
    main()
