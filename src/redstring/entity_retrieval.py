"""Phase 3 step 1: does the claim graph work as an index to the right text? No LLM calls.

python -m redstring.entity_retrieval   -> prints tables, writes results/phase3_retrieval_feasibility.json

Entities come from the Phase 2 claims (names + aliases, simple normalisation, no resolution). Each entity is
indexed to every vector chunk (100 words, 20 overlap) whose text names it, not only to the chunks that produced
claims. Questions are parsed for entity mentions (exact n-grams, then rapidfuzz near-matches), source names and
dates. Four strategies fill the same 2,000-token context as vector-2000 (evaluate.build_context):
  vector    the Phase 1 baseline (top 12 by cosine)
  entity    chunks naming a question entity
  filtered  entity chunks whose article matches the question's sources and dates
  hybrid    filtered first, then vector results up to the budget
  meta      diagnostic, no entities: vector results that pass the source/date filter first, then the rest
Candidates are ranked by how many distinct question entities they name, then by cosine similarity.
"""
import json
import re
from math import comb
from collections import Counter, defaultdict
from datetime import date, timedelta

import numpy as np
from rapidfuzz import fuzz, process

from redstring import vector
from redstring.data import load_multihop_corpus, load_multihop_questions
from redstring.evaluate import CONTEXT_TOKENS, RESULTS_DIR, RETRIEVE_K, TOKENIZERS, build_context, sample_dev
from redstring.recall import _squash

CLAIMS_FILE = RESULTS_DIR / "phase2_claims_all_wandb_extract-v4.json"
NAMED_TYPES = {"person", "org", "product", "event", "place"}  # dates, money, quantities do not identify a topic
MAX_NGRAM = 8
FUZZY_MIN = 90  # rapidfuzz ratio for a near-match ("Bankman Fried" ~ "bankman-fried" after normalisation)
FUZZY_MIN_CHARS = 6  # shorter n-grams only match exactly; fuzzy on short strings is noise
FUZZY_MIN_WORDS = 2  # one-word fuzzy matches were noise on dev ('Garcia' -> 'arcia', 'Williams' -> 'william')
STRATEGIES = ["vector", "entity", "filtered", "hybrid", "meta"]
HITS_KS = [4, 10]

_WORD = re.compile(r"[a-z0-9]+")
_MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
     "december"])}
_MONTHS.update({m[:3]: i for m, i in list(_MONTHS.items())} | {"sept": 9})
_MON = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DAY_DATE = re.compile(rf"\b({_MON})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", re.I)
_MONTH_DATE = re.compile(rf"\b({_MON})\.?,?\s+(\d{{4}})\b", re.I)
_BETWEEN = re.compile(r"\bbetween\b(.{0,120}?)\band\b(.{0,60})", re.I)


def norm(s: str) -> str:
    """Lowercase words; possessive 's and a leading 'the' dropped; punctuation becomes a word break."""
    words = _WORD.findall(s.lower().replace("’", "'").replace("'s ", " ").removesuffix("'s"))
    return " ".join(words[1:] if words[:1] == ["the"] and len(words) > 1 else words)


def _ngrams(words: list[str]):
    for n in range(min(MAX_NGRAM, len(words)), 0, -1):
        for i in range(len(words) - n + 1):
            yield i, n, " ".join(words[i:i + n])


# ---- entities and the mention index -------------------------------------------------------------------------

def load_entities(sources: set[str]) -> dict[str, set[str]]:
    """normalised name -> surface forms, from every kept claim's subject/object and aliases.
    Names need a capital or digit (named, not 'publishers'); outlet names are left to source parsing."""
    rows = json.loads(CLAIMS_FILE.read_text(encoding="utf-8"))["rows"]
    skip = {norm(s) for s in sources}
    out: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        for c in r["claims"]:
            for e in (c["subject"], c["object"]):
                if e["type"] not in NAMED_TYPES:
                    continue
                for name in [e["name"], *e["aliases"]]:
                    k = norm(name)
                    if len(k) >= 3 and re.search(r"[A-Z0-9]", name) and k not in skip:
                        out[k].add(name)
    return dict(out)


def mention_index(chunks: list[dict], names: set[str]) -> dict[str, set[int]]:
    """normalised name -> ids of every chunk whose title-less text names it (whole words)."""
    idx: dict[str, set[int]] = defaultdict(set)
    for ci, c in enumerate(chunks):
        for _, _, g in _ngrams(norm(c["text"]).split()):
            if g in names:
                idx[g].add(ci)
    return dict(idx)


# ---- question parsing ---------------------------------------------------------------------------------------

def link_entities(query: str, names: list[str], name_set: set[str]) -> list[dict]:
    """Longest non-overlapping n-grams that are entity names, exact first, then rapidfuzz near-matches.
    An n-gram must start with a word holding a capital or digit in the question (proper names), so 'apple pie' wording is skipped."""
    raw = re.findall(r"[A-Za-z0-9]+", query.replace("’", "'"))
    words = [w.lower() for w in raw]
    caps = [any(ch.isupper() or ch.isdigit() for ch in w) for w in raw]  # 'eBay', 'iPhone' count as names
    used, found = [False] * len(words), []
    for fuzzy in (False, True):
        for i, n, g in _ngrams(words):
            if any(used[i:i + n]) or not caps[i] or (i == 0 and n == 1 and not fuzzy and g in {"who", "which", "what", "did", "does", "is", "was"}):
                continue
            g2 = norm(g)
            if not fuzzy:
                hit = g2 if g2 in name_set else None
                score = 100
            else:
                if len(g2) < FUZZY_MIN_CHARS or n < FUZZY_MIN_WORDS:
                    continue
                m = process.extractOne(g2, names, scorer=fuzz.ratio, score_cutoff=FUZZY_MIN)
                hit, score = (m[0], m[1]) if m else (None, 0)
            if hit:
                used[i:i + n] = [True] * n
                found.append({"span": " ".join(raw[i:i + n]), "entity": hit, "score": round(score, 1)})
    return found


def source_aliases(sources: set[str]) -> dict[str, set[str]]:
    """lowercase phrase -> corpus sources it names: the full name, and its head before ' | ' or ' - '
    ('The Independent' -> both Independent sections)."""
    out: dict[str, set[str]] = defaultdict(set)
    for s in sources:
        out[s.lower()].add(s)
        head = re.split(r" \| | - |:", s)[0].strip()
        if len(head) >= 4:
            out[head.lower()].add(s)
    return dict(out)


def parse_sources(query: str, aliases: dict[str, set[str]]) -> tuple[set[str], str]:
    """(sources named, query with their spans blanked so entity linking does not see 'The Independent' again).
    Longest source phrases first; a shorter phrase inside an already matched one does not count again."""
    q, found = query, set()
    for a in sorted(aliases, key=len, reverse=True):
        for m in re.finditer(rf"(?<![a-z]){re.escape(a)}(?![a-z])", q.lower()):
            found |= aliases[a]
            q = q[:m.start()] + " " * len(a) + q[m.end():]
    return found, q


def parse_dates(query: str, default_year: int = 2023) -> list[tuple[date, date]]:
    """Inclusive date windows: a day ±1 (publish times are UTC), a month whole, 'between X and Y' as one range.
    Year-less dates take default_year (the corpus is Sept-Dec 2023)."""
    def days(text):
        out = []
        for m in _DAY_DATE.finditer(text):
            try:
                out.append(date(int(m[3] or default_year), _MONTHS[m[1].lower().rstrip(".")], int(m[2])))
            except ValueError:
                pass
        return out

    def months(text):
        spans = [m.span() for m in _DAY_DATE.finditer(text)]
        out = []
        for m in _MONTH_DATE.finditer(text):
            if any(s <= m.start() < e for s, e in spans):
                continue
            y, mo = int(m[2]), _MONTHS[m[1].lower().rstrip(".")]
            out.append((date(y, mo, 1), date(y + mo // 12, mo % 12 + 1, 1) - timedelta(days=1)))
        return out

    windows = []
    b = _BETWEEN.search(query)
    if b:
        lo = days(b[1]) or [w[0] for w in months(b[1])]
        hi = days(b[2]) or [w[1] for w in months(b[2])]
        if lo and hi and lo[-1] <= hi[0]:
            windows.append((lo[-1] - timedelta(days=1), hi[0] + timedelta(days=1)))
    windows += [(d - timedelta(days=1), d + timedelta(days=1)) for d in days(query)]
    windows += months(query)
    return windows


# ---- retrieval ----------------------------------------------------------------------------------------------

def rank(cands: set[int], qents: list[str], ment: dict[str, set[int]], sims: np.ndarray) -> list[int]:
    count = Counter(ci for e in qents for ci in ment.get(e, ()) if ci in cands)
    return sorted(cands, key=lambda ci: (-count[ci], -sims[ci]))


def retrieve(parsed: dict, chunks: list[dict], ment: dict[str, set[int]], sims: np.ndarray) -> dict[str, list[int]]:
    """Ranked chunk ids per strategy (the context builder cuts them to the budget)."""
    qents = sorted({e["entity"] for e in parsed["entities"]})
    by_vec = [int(i) for i in np.argsort(-sims)]
    linked = set().union(*(ment.get(e, set()) for e in qents)) if qents else set()

    def keep(ci):
        c = chunks[ci]
        if parsed["sources"] and c["source"] not in parsed["sources"]:
            return False
        d = date.fromisoformat(c["published_at"][:10])
        return not parsed["dates"] or any(lo <= d <= hi for lo, hi in parsed["dates"])

    entity = rank(linked, qents, ment, sims)
    filtered = [ci for ci in entity if keep(ci)]
    seen = set(filtered)
    meta = [ci for ci in by_vec if keep(ci)] if parsed["sources"] or parsed["dates"] else []
    return {"vector": by_vec[:RETRIEVE_K], "entity": entity, "filtered": filtered,
            "hybrid": filtered + [ci for ci in by_vec if ci not in seen],
            "meta": meta + [ci for ci in by_vec if not meta or not keep(ci)]}


def packed(ranked: list[int], chunks: list[dict], count) -> tuple[list[int], int]:
    """Chunk ids that fit the budget (same rule as build_context) and the context tokens they take."""
    ctx = build_context([chunks[ci] for ci in ranked[:60]], CONTEXT_TOKENS)  # 60 chunks >> any 2,000-token context
    n = ctx.count("\n\n[") + 1 if ctx else 0
    return ranked[:n], count(ctx) if ctx else 0


def score(q: dict, ids: list[int], chunks: list[dict], url_to_doc: dict[str, int]) -> dict:
    gold = {url_to_doc[e["url"]] for e in q["evidence_list"]}
    got = {chunks[ci]["doc_id"] for ci in ids}
    texts = [_squash(chunks[ci]["text"]) for ci in ids]
    return {"doc_recall": len(gold & got) / len(gold), "all_docs": gold <= got,
            "hit": any(_squash(e["fact"]) in t for e in q["evidence_list"] for t in texts)}


def hits_at(q: dict, ranked: list[int], chunks: list[dict], k: int) -> bool:
    texts = [_squash(chunks[ci]["text"]) for ci in ranked[:k]]
    return any(_squash(e["fact"]) in t for e in q["evidence_list"] for t in texts)


def date_check(q: dict, windows) -> str:
    """none = no date parsed; all / some / no_gold = how many gold articles' publish dates the windows cover."""
    if not windows:
        return "none"
    ds = [date.fromisoformat(e["published_at"][:10]) for e in q["evidence_list"]]
    inside = sum(any(lo <= d <= hi for lo, hi in windows) for d in ds)
    return "all" if inside == len(ds) else "some" if inside else "no_gold"


def main():
    questions, corpus = load_multihop_questions(), load_multihop_corpus()
    url_to_doc = {d["url"]: i for i, d in enumerate(corpus)}
    sources = {d["source"] for d in corpus}
    index = vector.VectorIndex(corpus)
    chunks, count = index.chunks, TOKENIZERS["o200k_base"]
    entities = load_entities(sources)
    names, name_set = sorted(entities), set(entities)
    ment = mention_index(chunks, name_set)
    src_alias = source_aliases(sources)
    ids = [i for i in sample_dev(questions, 50) if questions[i]["question_type"] != "null_query"]

    rows = []
    for i in ids:
        q = questions[i]
        srcs, masked = parse_sources(q["query"], src_alias)
        parsed = {"entities": link_entities(masked, names, name_set), "sources": srcs, "dates": parse_dates(q["query"])}
        qv = next(iter(index.model.query_embed(q["query"])))
        sims = index.vecs @ (qv / np.linalg.norm(qv))
        ranked = retrieve(parsed, chunks, ment, sims)
        gold_src = {e["source"] for e in q["evidence_list"]}
        row = {"id": i, "type": q["question_type"], "query": q["query"],
               "entities": parsed["entities"], "sources": sorted(parsed["sources"]),
               "dates": [[str(a), str(b)] for a, b in parsed["dates"]],
               "no_entities": not parsed["entities"], "no_source": not parsed["sources"],
               "source_missed": not gold_src <= parsed["sources"],
               "source_unnamed": any(s not in parsed["sources"] and s.lower() not in q["query"].lower() for s in gold_src),
               "date": date_check(q, parsed["dates"]),
               "gold": sorted({(e["source"], e["published_at"][:10], url_to_doc[e["url"]]) for e in q["evidence_list"]}),
               "strategies": {}}
        for s in STRATEGIES:
            ctx_ids, tok = packed(ranked[s], chunks, count)
            row["strategies"][s] = {**score(q, ctx_ids, chunks, url_to_doc), "tokens": tok, "n_chunks": len(ctx_ids),
                                    "candidates": len(ranked[s]), "docs": sorted({chunks[ci]["doc_id"] for ci in ctx_ids}),
                                    **{f"hits@{k}": hits_at(q, ranked[s], chunks, k) for k in HITS_KS}}
        rows.append(row)

    def summary(rs):
        out = {"n": len(rs), "no_entities": _mean(r["no_entities"] for r in rs),
               "no_source": _mean(r["no_source"] for r in rs), "source_missed": _mean(r["source_missed"] for r in rs),
               "source_parse_fail": _mean(r["source_missed"] and not r["source_unnamed"] for r in rs),
               **{f"date_{v}": _mean(r["date"] == v for r in rs) for v in ("none", "all", "some", "no_gold")}}
        for s in STRATEGIES:
            out[s] = {m: _mean(r["strategies"][s][m] for r in rs)
                      for m in ("doc_recall", "all_docs", "hit", *(f"hits@{k}" for k in HITS_KS), "tokens", "n_chunks")}
        return out

    types = sorted({r["type"] for r in rows})
    by_type = {t: summary([r for r in rows if r["type"] == t]) for t in types} | {"all": summary(rows)}
    hv = [r["strategies"]["hybrid"]["doc_recall"] - r["strategies"]["vector"]["doc_recall"] for r in rows]

    def paired(a, b, m, rs=rows):  # questions where only a / only b has metric m, exact McNemar p
        x = sum(r["strategies"][a][m] and not r["strategies"][b][m] for r in rs)
        y = sum(r["strategies"][b][m] and not r["strategies"][a][m] for r in rs)
        return {"only_" + a: x, "only_" + b: y, "p": round(mcnemar_p(x, y), 4)}

    tests = {f"{a}_vs_vector": {t: {m: paired(a, "vector", m, [r for r in rows if t == "all" or r["type"] == t])
                                    for m in ("all_docs", "hit")} for t in [*types, "all"]}
             for a in ("hybrid", "meta")}
    tests["hybrid_vs_meta"] = {"all": {m: paired("hybrid", "meta", m) for m in ("all_docs", "hit")}}
    out = {"split": "dev", "questions": "Phase 1 sample (sample_dev per_type=50, seed 0), null questions left out",
           "n": len(rows), "llm_calls": 0, "context_token_budget": CONTEXT_TOKENS, "vector_k": RETRIEVE_K,
           "chunks": len(chunks), "entities": len(entities), "entities_with_mentions": len(ment),
           "claims_file": str(CLAIMS_FILE), "fuzzy_min": FUZZY_MIN,
           "hybrid_vs_vector_doc_recall": {"better": sum(d > 0 for d in hv), "worse": sum(d < 0 for d in hv),
                                            "same": sum(d == 0 for d in hv)},
           "paired_tests": tests, "by_type": by_type, "rows": rows}
    (RESULTS_DIR / "phase3_retrieval_feasibility.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")

    print(f"{len(entities)} entity names, {len(ment)} found in {len(chunks)} chunks; {len(rows)} questions")
    print(f"{'type':<18}{'strategy':<10}{'docRec':>8}{'allDocs':>8}{'Hits@ctx':>9}{'Hits@4':>8}{'Hits@10':>8}{'tokens':>8}")
    for t, m in by_type.items():
        for s in STRATEGIES:
            x = m[s]
            print(f"{t:<18}{s:<10}{x['doc_recall']:>8.1%}{x['all_docs']:>8.1%}{x['hit']:>9.1%}{x['hits@4']:>8.1%}"
                  f"{x['hits@10']:>8.1%}{x['tokens']:>8.0f}")
        print(f"{'':<18}no entities {m['no_entities']:.1%}, no source {m['no_source']:.1%}, gold source missed "
              f"{m['source_missed']:.1%}, no date {m['date_none']:.1%}, date misses all gold {m['date_no_gold']:.1%}")
    print("hybrid vs vector doc recall per question:", out["hybrid_vs_vector_doc_recall"])
    print(json.dumps(tests, indent=1))


def mcnemar_p(b: int, c: int) -> float:
    """Exact two-sided McNemar (same as scripts/compare_runs.py)."""
    n = b + c
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0


def _mean(xs) -> float:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


if __name__ == "__main__":
    main()
