"""Phase 1 baseline harness: closed-book and vector-RAG answers on MultiHop-RAG dev, scored per question type.

python -m redstring.evaluate --provider groq --per-type 10 --samples 5   # smoke
python -m redstring.evaluate --provider groq --per-type 50               # baseline (--per-type 0 = whole dev set)
python -m redstring.evaluate --provider wandb --per-type 50              # same on W&B Inference (WANDB_PROJECT set)
python -m redstring.evaluate --provider litellm --model redstring-main --per-type 1 --types inference_query  # via local proxy
python -m redstring.evaluate --provider wandb --modes vector hybrid   # Phase 3: entity-index hybrid vs vector-2000
One run uses one provider and one model, never switching. Every LLM reply is cached, so an interrupted run
(rate limit, daily cap) resumes where it stopped.
"""
import argparse
import datetime
import json
import os
import random
import re
import subprocess
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path

import openai
import tiktoken

from redstring import vector
from redstring.data import load_multihop_corpus, load_multihop_questions, load_split
from redstring.llm import LITELLM_DEFAULT_ALIAS, complete, litellm_backend, sha256

PROMPT_VERSION = "baseline-v2"
TEMPERATURE = 0  # greedy decoding: reruns and provider comparisons see the same answers; part of the cache key via params
CONTEXT_TOKENS = 2000  # retrieved-context budget per prompt
RETRIEVE_K = 12  # from results/retrieval_recall.json: smallest k where doc recall stops improving, within 2,000 tokens
HYBRID_K = 60  # hybrid ranks every chunk; 60 is far more than fit in 2,000 tokens, so the budget decides
_O200K = tiktoken.get_encoding("o200k_base")  # gpt-oss tokenizer
PRICE = {"openai/gpt-oss-120b": (0.15, 0.60), "openai/gpt-oss-20b": (0.05, 0.20)}  # W&B USD / 1M tokens, 2026-12-04
TOKENIZERS = {"o200k_base": lru_cache(maxsize=500_000)(lambda s: len(_O200K.encode(s))),  # chunk parts repeat a lot
              "chars/4": lambda s: len(s) // 4 + 1}  # chars/4 only to reproduce the vector-800 run, which used it
MAX_ANSWER_WORDS = 8
REFUSAL = "Insufficient information."
TYPES = ["comparison_query", "inference_query", "temporal_query", "null_query"]
RESULTS_DIR = Path("results")

SYSTEM = (
    "{source}\n"
    "Reply with ONLY the final answer, nothing else: no explanation, no full sentence, no markdown.\n"
    "- Yes/no question: reply exactly `Yes` or `No`.\n"
    '- Question offering two options ("A or B"): reply with the chosen option only, one or two words.\n'
    "- Question asking who, which or what: reply with the name only.\n"
    f"- If the question cannot be answered reliably: reply exactly `{REFUSAL}`"
)
SOURCE = {"closed_book": "Answer the question from your own knowledge.",
          "vector": "Answer the question using only the context provided."}
RETRIEVER_MODES = ("hybrid", "meta", "twostage", "decomp", "decomp2", "decomp2_hybrid")  # Phase 3 retrievers (entity_retrieval.make_retriever)
PROMPT = {"closed_book": "closed_book", "vector": "vector"} | {m: "vector" for m in RETRIEVER_MODES}  # same answer prompt

# Canonical labels. Comparison/temporal gold mixes Yes/no with the option word of an "A or B" question
# (Agree, Align, Similar, Consistent... = the affirmative option; Different aspects = the negative one).
_YES = {"yes", "true", "agree", "agreement", "align", "aligned", "similar", "consistent", "consistently", "consistency"}
_NO = {"no", "false", "disagree", "disagreement", "inconsistent", "different", "different aspects"}
_INSUFFICIENT = {"insufficient", "not enough information", "no information", "cannot be determined",
                 "unable to determine", "unanswerable", "unknown", "i do not know", "i dont know"}


def normalize(text: str) -> str:
    """Canonical label: yes / no / insufficient, else the lowercased entity string without
    parentheticals, punctuation and articles ("The European Commission." -> "european commission")."""
    t = re.sub(r"\([^)]*\)", " ", text.lower()).replace("'", "").replace("’", "")
    t = " ".join(w for w in re.sub(r"[^\w\s]", " ", t).split() if w not in ("a", "an", "the"))
    if t in _YES:
        return "yes"
    if t in _NO:
        return "no"
    if t in _INSUFFICIENT or t.startswith("insufficient"):
        return "insufficient"
    return t


def is_refusal(text: str) -> bool:
    return normalize(text) == "insufficient"


def parse_answer(text: str | None) -> str | None:
    """Strict: exactly one non-empty line of at most MAX_ANSWER_WORDS words. Anything else is unparseable (None)."""
    lines = [ln.strip() for ln in (text or "").strip().splitlines() if ln.strip()]
    if len(lines) != 1:
        return None
    ans = lines[0].strip("*_`\"' ").rstrip(".").strip()
    return ans if ans and len(ans.split()) <= MAX_ANSWER_WORDS else None


def bootstrap_ci(xs: list[float], n: int = 2000, seed: int = 0) -> tuple[float, float]:
    """95% percentile bootstrap interval of the mean."""
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(xs, k=len(xs))) / len(xs) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def sample_dev(questions: list[dict], per_type: int, seed: int = 0) -> list[int]:
    """Fixed per-type sample of the dev split (0 = all). Same seed -> nested samples (10 is a prefix of 50)."""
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


def pack(chunks: list[dict], budget: int | None = CONTEXT_TOKENS, tokenizer: str = "o200k_base") -> list[str]:
    """Context parts of the best-ranked whole chunks, in rank order, until the next one would exceed the token
    budget (None = no budget)."""
    count = TOKENIZERS[tokenizer]
    parts, used = [], 0
    for c in chunks:
        part = f"[{len(parts) + 1}] Source: {c['source']} | Published: {c['published_at'][:10]} | Title: {c['title']}\n{c['text']}"
        if budget is not None and used + count(part) > budget:
            break
        parts.append(part)
        used += count(part)
    return parts


def build_context(chunks: list[dict], budget: int | None = CONTEXT_TOKENS, tokenizer: str = "o200k_base") -> str:
    return "\n\n".join(pack(chunks, budget, tokenizer))


def system_prompt(mode: str) -> str:
    return SYSTEM.format(source=SOURCE[PROMPT[mode]])


def answer(mode: str, query: str, provider: str, index=None, k: int = RETRIEVE_K, budget: int = CONTEXT_TOKENS,
           tokenizer: str = "o200k_base", model: str | None = None) -> dict:
    ctx_docs, ctx_tokens = None, 0
    if mode == "closed_book":
        user = query
    else:
        chunks = index.search(query, k)
        retrieval_usage = getattr(index, "last_usage", None)  # decomp: the question-decomposition call
        parts = pack(chunks, budget, tokenizer)
        ctx_docs = [c["doc_id"] for c in chunks[:len(parts)]]
        ctx_tokens = TOKENIZERS[tokenizer]("\n\n".join(parts))
        user = "Context:\n" + "\n\n".join(parts) + f"\n\nQuestion: {query}"
    msgs = [{"role": "system", "content": system_prompt(mode)}, {"role": "user", "content": user}]
    waits = []  # rate-limit errors waited out for this question, kept in the row
    for attempt in range(20):
        try:
            r = complete("answer", msgs, prompt_version=f"{PROMPT_VERSION}-{PROMPT[mode]}", evaluation=True,
                         provider=provider, model=model, reasoning_effort="low", temperature=TEMPERATURE)
            return {**r, "rate_limit_waits": waits, "context_docs": ctx_docs, "context_tokens": ctx_tokens,
                    "retrieval_usage": None if mode == "closed_book" else retrieval_usage}
        except openai.RateLimitError as e:  # per-minute limit: wait. per-day limit: stop; rerun later resumes from cache
            waits.append(str(e)[:300])
            print(f"  rate limited ({len(waits)}): {str(e)[:160]}", flush=True)
            if "day" in str(e).lower():
                raise SystemExit(f"Daily limit hit on {provider}. Rerun the same command later; cached answers are reused.\n{e}")
            time.sleep(30)
    raise SystemExit(f"Still rate-limited on {provider} after 20 waits.")


def score(rows: list[dict]) -> dict:
    """rows: {type, gold, pred (None = unparseable), tokens}. Unparseable replies count as wrong."""
    out = {}
    for t in TYPES:
        rs = [r for r in rows if r["type"] == t]
        if not rs:
            continue
        hits = [float(r["pred"] is not None and normalize(r["pred"]) == normalize(r["gold"])) for r in rs]
        majority = Counter(normalize(r["gold"]) for r in rs).most_common(1)[0][0]
        out[t] = {"n": len(rs), "acc": sum(hits) / len(rs), "ci": bootstrap_ci(hits),
                  "majority": sum(normalize(r["gold"]) == majority for r in rs) / len(rs)}
    answerable = [r for r in rows if r["type"] != "null_query"]
    out["false_refusal_rate"] = sum(r["pred"] is not None and is_refusal(r["pred"]) for r in answerable) / max(len(answerable), 1)
    out["unparsed"] = sum(r["pred"] is None for r in rows)
    out["tokens_per_question"] = sum(r["tokens"] for r in rows) / len(rows)
    out["prompt_tokens_per_question"] = sum(r["prompt_tokens"] for r in rows) / len(rows)
    return out


def run(mode: str, provider: str, ids: list[int], questions: list[dict], index=None, **settings) -> list[dict]:
    rows = []
    for n, i in enumerate(ids, 1):
        q = questions[i]
        r = answer(mode, q["query"], provider, index, **settings)
        usage = r["usage"] or {}
        rows.append({"id": i, "type": q["question_type"], "gold": q["answer"], "raw": r["text"], "pred": parse_answer(r["text"]),
                     "tokens": usage.get("total_tokens", 0), "prompt_tokens": usage.get("prompt_tokens", 0),
                     "completion_tokens": usage.get("completion_tokens", 0),
                     "provider": r["provider"], "model": r["model"],
                     "backend_model": r.get("backend_model") or r["model"],  # cache entries older than this field
                     "deployment_id": r.get("deployment_id"), "attempted_fallbacks": r.get("attempted_fallbacks"),
                     "attempted_retries": r.get("attempted_retries"), "client_retries": r.get("client_retries"),
                     "latency_ms": r.get("latency_ms"),
                     "cached": r.get("cached"), "rate_limit_waits": r.get("rate_limit_waits", []),
                     "context_docs": r.get("context_docs"), "context_tokens": r.get("context_tokens"),
                     "retrieval_usage": r.get("retrieval_usage")})
        if rows[-1]["backend_model"] != rows[0]["backend_model"]:
            raise RuntimeError(f"Backend model changed mid-run: row {i} got {rows[-1]['backend_model']!r}, "
                               f"first row got {rows[0]['backend_model']!r}. Aborting; results not written.")
        if n % 25 == 0:
            print(f"  {mode}: {n}/{len(ids)}", flush=True)
    if len({(r["provider"], r["model"]) for r in rows}) != 1:
        raise RuntimeError("Run mixed providers/models; refusing to report it")
    return rows


def format_table(scores: dict[str, dict]) -> str:
    modes = list(scores)
    lines = [f"{'type':<18}{'n':>5}{'majority':>10}" + "".join(f"{m:>26}" for m in modes)]
    for t in TYPES:
        first = scores[modes[0]].get(t)
        if not first:
            continue
        cells = "".join(f"{s[t]['acc']:>9.1%} [{s[t]['ci'][0]:.1%}, {s[t]['ci'][1]:.1%}]".rjust(26) for s in scores.values())
        lines.append(f"{t:<18}{first['n']:>5}{first['majority']:>10.1%}{cells}")
    for label, key, fmt in [("false refusals", "false_refusal_rate", "{:.1%}"), ("unparsed replies", "unparsed", "{}"),
                            ("prompt tokens / question", "prompt_tokens_per_question", "{:.0f}"),
                            ("total tokens / question", "tokens_per_question", "{:.0f}")]:
        lines.append(f"{label:<33}" + "".join(fmt.format(s[key]).rjust(26) for s in scores.values()))
    return "\n".join(lines)


def report(paths: list[str], out: Path = RESULTS_DIR / "phase1_baseline.md"):
    """Combine finished result files into one table (printed and written as markdown)."""
    metas = [json.loads(Path(p).read_text(encoding="utf-8"))["meta"] for p in paths]
    table = format_table({m["label"]: m["scores"] for m in metas})
    settings = "\n".join(f"- `{m['label']}`: {m['provider']} `{m['model']}`, n={m['n']}"
                         + (f", k={m['retrieve_k']}, context budget {m['context_token_budget']} tokens ({m['tokenizer']}),"
                            f" {m['chunk_words']}-word chunks" if m["mode"] == "vector" else "") for m in metas)
    out.write_text(f"# Phase 1 baseline (MultiHop-RAG dev, 50 per type)\n\nAccuracy with 95% bootstrap CI.\n\n"
                   f"```\n{table}\n```\n\n{settings}\n", encoding="utf-8")
    print(table, f"\n\nwrote {out}")


def print_samples(rows_by_mode: dict[str, list[dict]], n: int):
    for mode, rows in rows_by_mode.items():
        for t in TYPES:
            print(f"\n--- {mode} / {t}: prediction | gold | normalised pred -> gold | match")
            for r in [r for r in rows if r["type"] == t][:n]:
                p = normalize(r["pred"]) if r["pred"] is not None else "UNPARSED"
                print(f"  {(r['pred'] if r['pred'] is not None else repr(r['raw']))[:40]!r:<44}| {r['gold'][:30]!r:<34}| {p[:25]} -> {normalize(r['gold'])[:25]}"
                      f" | {'OK' if p == normalize(r['gold']) else 'X'}")


def code_commit() -> str:
    """HEAD, with '+dirty' when tracked source files differ from it (results then are not reproducible from HEAD)."""
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no", "src", "scripts"],
                           capture_output=True, text=True).stdout.strip()
    return head + ("+dirty" if dirty else "")


def usage(rows: list[dict]) -> dict:
    """Token totals (cached answers report the usage of their original call) and USD cost at W&B list prices."""
    p, c = sum(r["prompt_tokens"] for r in rows), sum(r["completion_tokens"] for r in rows)
    rus = [r["retrieval_usage"] for r in rows if r.get("retrieval_usage")]
    rp, rc = sum(u["prompt_tokens"] for u in rus), sum(u["completion_tokens"] for u in rus)
    pin, pout = PRICE.get(rows[0]["model"], (0.0, 0.0))
    return {"prompt_tokens": p, "completion_tokens": c, "total_tokens": p + c,
            "context_tokens": sum(r.get("context_tokens") or 0 for r in rows),
            "cost_usd": round((p * pin + c * pout) / 1e6, 4), "uncached_calls": sum(not r["cached"] for r in rows),
            "retrieval_prompt_tokens": rp, "retrieval_completion_tokens": rc,
            "retrieval_cost_usd": round((rp * pin + rc * pout) / 1e6, 4),
            "total_cost_usd": round(((p + rp) * pin + (c + rc) * pout) / 1e6, 4)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--provider", default=os.environ.get("REDSTRING_PROVIDER") or "groq", choices=["groq", "openrouter", "wandb", "litellm"])
    p.add_argument("--model", help=f"LiteLLM model alias (--provider litellm only; default {LITELLM_DEFAULT_ALIAS})")
    p.add_argument("--modes", nargs="+", default=["closed_book", "vector"], choices=["closed_book", "vector", *RETRIEVER_MODES])
    p.add_argument("--per-type", type=int, default=50)
    p.add_argument("--types", nargs="+", default=TYPES, choices=TYPES, help="run only these question types")
    p.add_argument("--context-tokens", type=int, default=CONTEXT_TOKENS)
    p.add_argument("--k", type=int, default=RETRIEVE_K, help="chunks retrieved before packing to the budget")
    p.add_argument("--tokenizer", default="o200k_base", choices=list(TOKENIZERS))
    p.add_argument("--samples", type=int, default=0, help="print N predictions per type next to gold")
    p.add_argument("--report", nargs="+", metavar="RESULT_JSON", help="only combine finished result files into one table")
    args = p.parse_args()
    if args.report:
        return report(args.report)
    if args.model and args.provider != "litellm":
        p.error("--model selects a LiteLLM alias; use it with --provider litellm")
    if args.provider == "litellm":
        args.model = args.model or LITELLM_DEFAULT_ALIAS
        litellm_backend(args.model)  # fail fast before loading data: proxy up, key accepted, alias served

    questions = load_multihop_questions()
    ids = [i for i in sample_dev(questions, args.per_type) if questions[i]["question_type"] in args.types]
    corpus = load_multihop_corpus()
    index = vector.VectorIndex(corpus) if set(args.modes) - {"closed_book"} else None
    retrievers = {}
    if set(RETRIEVER_MODES) & set(args.modes):
        from redstring.entity_retrieval import make_retriever  # imports evaluate: load lazily
        retrievers = {m: make_retriever(m, corpus, index, args.provider) for m in args.modes if m in RETRIEVER_MODES}
    settings = {"k": args.k, "budget": args.context_tokens, "tokenizer": args.tokenizer, "model": args.model}
    commit = code_commit()
    scores, all_rows = {}, {}
    RESULTS_DIR.mkdir(exist_ok=True)
    for mode in args.modes:
        label = mode if mode == "closed_book" else f"{mode}-{args.context_tokens}"
        mode_settings = {**settings, "k": HYBRID_K if mode in retrievers else args.k}
        rows = all_rows[label] = run(mode, args.provider, ids, questions, retrievers.get(mode, index), **mode_settings)
        scores[label] = score(rows)
        retrieval = {} if mode == "closed_book" else {
            "context_token_budget": args.context_tokens, "retrieve_k": mode_settings["k"], "tokenizer": args.tokenizer,
            "chunk_words": vector.CHUNK_WORDS, "chunk_overlap": vector.OVERLAP, "embedding_model": vector.MODEL}
        if mode in retrievers:
            retrieval |= retrievers[mode].describe()
        meta = {"phase": 3 if mode in retrievers else 1, "split": "dev", "mode": mode, "label": label,
                "provider": rows[0]["provider"], "model": rows[0]["model"], "backend_model": rows[0]["backend_model"],
                "prompt_version": PROMPT_VERSION, "prompt_sha256": sha256(system_prompt(mode)),
                "temperature": TEMPERATURE, "reasoning_effort": "low", "code_commit": commit,
                "per_type": args.per_type, "types": args.types, "n": len(ids), "date": datetime.date.today().isoformat(),
                "scores": scores[label], "usage": usage(rows), "retrieval": retrieval, **retrieval}
        tag = meta["provider"] if args.provider != "litellm" else f"litellm-{args.model}"
        out = RESULTS_DIR / f"dev_{tag}_{label}_t{TEMPERATURE}_n{len(ids)}.json"
        out.write_text(json.dumps({"meta": meta, "rows": rows}, indent=1), encoding="utf-8")
        bad = [r for r in rows if r["pred"] is None]
        if bad:  # unparseable replies are logged, never silently fixed
            (RESULTS_DIR / f"unparsed_{tag}_{label}_t{TEMPERATURE}_n{len(ids)}.jsonl").write_text(
                "\n".join(json.dumps({"id": r["id"], "raw": r["raw"]}) for r in bad), encoding="utf-8")
    print(format_table(scores))
    if args.samples:
        print_samples(all_rows, args.samples)


if __name__ == "__main__":
    main()
