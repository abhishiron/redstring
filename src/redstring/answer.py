"""Answer prompts, context packing and short-label parsing. The label prompt and context format are the Phases 1-3
benchmark ones, unchanged: the benchmark reproduction depends on them byte for byte."""
import re
from functools import lru_cache

import tiktoken

PROMPT_VERSION = "baseline-v2"
TEMPERATURE = 0  # greedy decoding: reruns and provider comparisons see the same answers; part of the cache key via params
CONTEXT_TOKENS = 2000  # retrieved-context budget per prompt
_O200K = tiktoken.get_encoding("o200k_base")  # gpt-oss tokenizer
PRICE = {"openai/gpt-oss-120b": (0.15, 0.60), "openai/gpt-oss-20b": (0.05, 0.20)}  # W&B USD / 1M tokens, 2026-12-04
TOKENIZERS = {"o200k_base": lru_cache(maxsize=500_000)(lambda s: len(_O200K.encode(s))),  # chunk parts repeat a lot
              "chars/4": lambda s: len(s) // 4 + 1}  # chars/4 only to reproduce the vector-800 run, which used it
MAX_ANSWER_WORDS = 8
REFUSAL = "Insufficient information."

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



LABEL_SYSTEM = SYSTEM.format(source=SOURCE["vector"])  # the Phases 1-3 retrieval answer prompt
LABEL_PROMPT_VERSION = f"{PROMPT_VERSION}-vector"
