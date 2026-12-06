"""Phase 3 retrieval: the claim graph as an index to the right text. No LLM calls.

python -m redstring.entity_retrieval            step 1 feasibility on the 150 -> results/phase3_retrieval_feasibility.json
python -m redstring.entity_retrieval --tune     ranking fixes tuned on the tuning set -> results/phase3_tuning.json
python -m redstring.entity_retrieval --final    best tuned config once on the 150 -> results/phase3_retrieval_final.json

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
Ranking fixes (step 3, each behind its own Config field, defaults = the step 1 hybrid):
  cap     at most `cap` chunks per article in the entity part; the rest can still come back through the vector fill
  dates   "boost": parsed publish dates raise a chunk's rank (+date_boost) instead of filtering; only dates next to
          a publication cue ("published on", "reported on", "article from") count, so "as of July 2023" is ignored
  idf     provisional: each question entity weighs log(articles / articles naming it) ** idf instead of 1
"""
import argparse
import itertools
import json
import math
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from math import comb

import numpy as np
from rapidfuzz import fuzz, process

from redstring import vector
from redstring.data import load_multihop_corpus, load_multihop_questions
from redstring.evaluate import CONTEXT_TOKENS, RESULTS_DIR, RETRIEVE_K, TOKENIZERS, code_commit, pack, sample_dev
from redstring.recall import _squash

CLAIMS_FILE = RESULTS_DIR / "phase2_claims_all_wandb_extract-v4.json"
NAMED_TYPES = {"person", "org", "product", "event", "place"}  # dates, money, quantities do not identify a topic
MAX_NGRAM = 8
FUZZY_MIN = 90  # rapidfuzz ratio for a near-match ("Bankman Fried" ~ "bankman-fried" after normalisation)
FUZZY_MIN_CHARS = 6  # shorter n-grams only match exactly; fuzzy on short strings is noise
FUZZY_MIN_WORDS = 2  # one-word fuzzy matches were noise on dev ('Garcia' -> 'arcia', 'Williams' -> 'william')
STRATEGIES = ["vector", "entity", "filtered", "hybrid", "meta"]
HITS_KS = [4, 10]
RETRIEVAL = {"context_token_budget": CONTEXT_TOKENS, "tokenizer": "o200k_base", "chunk_words": vector.CHUNK_WORDS,
             "chunk_overlap": vector.OVERLAP, "embedding_model": vector.MODEL, "vector_k": RETRIEVE_K,
             "claims_file": str(CLAIMS_FILE), "fuzzy_min": FUZZY_MIN}

_WORD = re.compile(r"[a-z0-9]+")
_MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
     "december"])}
_MONTHS.update({m[:3]: i for m, i in list(_MONTHS.items())} | {"sept": 9})
_MON = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DAY_DATE = re.compile(rf"\b({_MON})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", re.I)
_MONTH_DATE = re.compile(rf"\b({_MON})\.?,?\s+(\d{{4}})\b", re.I)
_BETWEEN = re.compile(r"\bbetween\b(.{0,120}?)\band\b(.{0,60})", re.I)
_PUBLISH_CUE = re.compile(r"\b(?:published|reported|report|reports|article|articles|story|posted|wrote|piece|coverage)\b",
                          re.I)
_CONTENT_CUE = re.compile(r"\b(?:as of|during|starting|since|until|by|before|in)\s*$", re.I)
CUE_CHARS = 80  # how far before a date a publication cue may be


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


def _is_publish(query: str, pos: int) -> bool:
    """A date names a publication when a cue word precedes it closely and it is not 'as of / during / since X'."""
    before = query[max(0, pos - CUE_CHARS):pos]
    return bool(_PUBLISH_CUE.search(before)) and not _CONTENT_CUE.search(before)


def parse_dates(query: str, default_year: int = 2023, publish_only: bool = False) -> list[tuple[date, date]]:
    """Inclusive date windows: a day ±1 (publish times are UTC), a month whole, 'between X and Y' as one range.
    Year-less dates take default_year (the corpus is Sept-Dec 2023). publish_only keeps only dates that follow a
    publication cue (_is_publish); content dates such as 'as of July 2023' are then dropped."""
    def ok(pos):
        return not publish_only or _is_publish(query, pos)

    def days(text, off=0):
        out = []
        for m in _DAY_DATE.finditer(text):
            if not ok(off + m.start()):
                continue
            try:
                out.append(date(int(m[3] or default_year), _MONTHS[m[1].lower().rstrip(".")], int(m[2])))
            except ValueError:
                pass
        return out

    def months(text, off=0):
        spans = [m.span() for m in _DAY_DATE.finditer(text)]
        out = []
        for m in _MONTH_DATE.finditer(text):
            if any(s <= m.start() < e for s, e in spans) or not ok(off + m.start()):
                continue
            y, mo = int(m[2]), _MONTHS[m[1].lower().rstrip(".")]
            out.append((date(y, mo, 1), date(y + mo // 12, mo % 12 + 1, 1) - timedelta(days=1)))
        return out

    windows = []
    b = _BETWEEN.search(query)
    if b and ok(b.start()):
        lo = days(b[1]) or [w[0] for w in months(b[1])]
        hi = days(b[2]) or [w[1] for w in months(b[2])]
        if lo and hi and lo[-1] <= hi[0]:
            windows.append((lo[-1] - timedelta(days=1), hi[0] + timedelta(days=1)))
    windows += [(d - timedelta(days=1), d + timedelta(days=1)) for d in days(query)]
    windows += months(query)
    return windows


# ---- retrieval ----------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Config:
    cap: int | None = None  # max chunks per article in the entity part (None = no cap)
    dates: str = "filter"  # "filter" (step 1) or "boost"
    date_boost: float = 1.0  # rank bonus for a chunk inside a parsed publish-date window (dates="boost")
    idf: float = 0.0  # 0 = each question entity counts 1; a > 0: log(N / df) ** a (provisional)
    mode: str = "hybrid"  # hybrid | meta (vector + source/date filter only) | twostage (step 5)
    articles: int = 4  # twostage: candidate articles kept in stage 1 (0 = every candidate article)
    per_article: int = 3  # twostage: chunks per article, the most question-similar ones

    def label(self) -> str:
        parts = [f"cap={self.cap}"] if self.cap else []
        parts += [f"boost={self.date_boost:g}"] if self.dates == "boost" else []
        parts += [f"idf={self.idf:g}"] if self.idf else []
        parts += [f"articles={self.articles},per_article={self.per_article}"] if self.mode == "twostage" else []
        return self.mode + ("[" + ",".join(parts) + "]" if parts else "")


class Retriever:
    """Entity-mention index over the vector chunks plus question parsing; `search` gives the hybrid ranking."""

    def __init__(self, corpus: list[dict], index: vector.VectorIndex, config: Config = Config()):
        self.index, self.chunks, self.config = index, index.chunks, config
        sources = {d["source"] for d in corpus}
        self.entities = load_entities(sources)
        self.names, self.name_set = sorted(self.entities), set(self.entities)
        self.ment = mention_index(self.chunks, self.name_set)
        self.src_alias = source_aliases(sources)
        self.pub = [date.fromisoformat(c["published_at"][:10]) for c in self.chunks]
        self.doc_chunks: dict[int, list[int]] = defaultdict(list)
        for ci, c in enumerate(self.chunks):
            self.doc_chunks[c["doc_id"]].append(ci)
        df = {e: len({self.chunks[ci]["doc_id"] for ci in cis}) for e, cis in self.ment.items()}
        self.idf = {e: math.log(len(corpus) / n) for e, n in df.items()}

    def parse(self, query: str) -> dict:
        srcs, masked = parse_sources(query, self.src_alias)
        return {"entities": link_entities(masked, self.names, self.name_set), "sources": srcs,
                "dates": parse_dates(query), "publish_dates": parse_dates(query, publish_only=True)}

    def sims(self, query: str) -> np.ndarray:
        qv = next(iter(self.index.model.query_embed(query)))
        return self.index.vecs @ (qv / np.linalg.norm(qv))

    def ranked(self, parsed: dict, sims: np.ndarray, by_vec: list[int] | None = None,
               config: Config | None = None) -> dict[str, list[int]]:
        """Ranked chunk ids per strategy (the context builder cuts them to the budget); 'hybrid' follows config."""
        cfg = config or self.config
        by_vec = by_vec if by_vec is not None else [int(i) for i in np.argsort(-sims)]
        qents = sorted({e["entity"] for e in parsed["entities"]})
        linked = set().union(*(self.ment.get(e, set()) for e in qents)) if qents else set()

        def in_source(ci):
            return not parsed["sources"] or self.chunks[ci]["source"] in parsed["sources"]

        def in_dates(ci, windows):
            return any(lo <= self.pub[ci] <= hi for lo, hi in windows)

        def keep(ci):
            return in_source(ci) and (not parsed["dates"] or in_dates(ci, parsed["dates"]))

        def order(cands, weight, bonus=lambda ci: 0.0):
            score = defaultdict(float)
            for e in qents:
                for ci in self.ment.get(e, ()):
                    if ci in cands:
                        score[ci] += weight(e)
            return sorted(cands, key=lambda ci: (-(score[ci] + bonus(ci)), -sims[ci]))

        entity = order(linked, lambda e: 1.0)
        filtered = [ci for ci in entity if keep(ci)]
        meta = [ci for ci in by_vec if keep(ci)] if parsed["sources"] or parsed["dates"] else []
        out = {"vector": by_vec[:RETRIEVE_K], "entity": entity, "filtered": filtered,
               "meta": meta + [ci for ci in by_vec if not meta or not keep(ci)]}

        weight = (lambda e: self.idf.get(e, 0.0) ** cfg.idf) if cfg.idf else (lambda e: 1.0)
        if cfg.dates == "boost":
            win = parsed["publish_dates"]
            head = order({ci for ci in linked if in_source(ci)}, weight,
                         lambda ci: cfg.date_boost if win and in_dates(ci, win) else 0.0)
        else:
            head = filtered if not cfg.idf else order({ci for ci in linked if keep(ci)}, weight)
        if cfg.cap:
            per_doc = defaultdict(int)
            capped = []
            for ci in head:
                d = self.chunks[ci]["doc_id"]
                if per_doc[d] < cfg.cap:
                    per_doc[d] += 1
                    capped.append(ci)
            head = capped
        seen = set(head)
        out["hybrid"] = head + [ci for ci in by_vec if ci not in seen]
        if cfg.mode == "twostage":
            out["twostage"] = self._twostage(parsed, linked, qents, weight, sims, by_vec, cfg, in_source, in_dates)
        out["main"] = out[cfg.mode]  # the configured strategy
        return out

    def _twostage(self, parsed, linked, qents, weight, sims, by_vec, cfg, in_source, in_dates) -> list[int]:
        """Stage 1: candidate articles = articles of entity-linked chunks passing the source (and date) filter,
        ranked by the weight of distinct question entities they name, then their best chunk's similarity; top
        cfg.articles kept. Stage 2: from each, its cfg.per_article chunks most similar to the question (any chunk
        of the article, linked or not), all ordered by similarity; then the vector fill."""
        filt = parsed["dates"] if cfg.dates == "filter" else []
        win = parsed["publish_dates"] if cfg.dates == "boost" else []
        ents_in: dict[int, set[str]] = defaultdict(set)
        for e in qents:
            for ci in self.ment.get(e, ()):
                if ci in linked and in_source(ci) and (not filt or in_dates(ci, filt)):
                    ents_in[self.chunks[ci]["doc_id"]].add(e)
        best = {d: max(sims[ci] for ci in self.doc_chunks[d]) for d in ents_in}

        def art_score(d):
            bonus = cfg.date_boost if win and in_dates(self.doc_chunks[d][0], win) else 0.0
            return sum(weight(e) for e in ents_in[d]) + bonus

        docs = sorted(ents_in, key=lambda d: (-art_score(d), -best[d]))[:cfg.articles or None]  # 0 = all
        head = [ci for d in docs for ci in sorted(self.doc_chunks[d], key=lambda ci: -sims[ci])[:cfg.per_article]]
        head.sort(key=lambda ci: -sims[ci])
        seen = set(head)
        return head + [ci for ci in by_vec if ci not in seen]

    def describe(self) -> dict:
        """Retrieval config for result-file metadata."""
        return {"strategy": self.config.label(), "config": asdict(self.config), "claims_file": str(CLAIMS_FILE)}

    def search(self, query: str, k: int) -> list[dict]:
        """Hybrid ranking as chunk dicts (VectorIndex.search interface, used by evaluate.answer)."""
        sims = self.sims(query)
        return [{**self.chunks[ci], "score": float(sims[ci])}
                for ci in self.ranked(self.parse(query), sims)["main"][:k]]


TWOSTAGE_FILE = RESULTS_DIR / "phase3_twostage_tuning.json"
DECOMP_FILE = RESULTS_DIR / "phase3_decomp_tuning.json"


def tuned_config(path) -> Config:
    """The tuning-set winner stored by --tune-twostage / decompose --tune."""
    return Config(**json.loads(path.read_text(encoding="utf-8"))["best_config"])


def make_retriever(mode: str, corpus: list[dict], index: vector.VectorIndex, provider: str | None = None):
    """Retriever for an evaluate.py mode. twostage and decomp use their tuning-set winners."""
    if mode == "hybrid":
        return Retriever(corpus, index, Config())
    if mode == "meta":
        return Retriever(corpus, index, Config(mode="meta"))
    if mode == "twostage":
        return Retriever(corpus, index, tuned_config(TWOSTAGE_FILE))
    if mode == "decomp":
        from redstring.decompose import DecompRetriever
        return DecompRetriever(Retriever(corpus, index, tuned_config(DECOMP_FILE)), provider)
    if mode == "decomp2":  # v2 decomposition prompt (no guessed answers), same tuned base retriever
        from redstring.decompose import DecompRetriever
        return DecompRetriever(Retriever(corpus, index, tuned_config(DECOMP_FILE)), provider, "v2")
    if mode == "decomp2_hybrid":  # ablation: v2 decomposition with the hybrid base
        from redstring.decompose import DecompRetriever
        return DecompRetriever(Retriever(corpus, index, Config()), provider, "v2")
    raise ValueError(mode)


def packed(ranked: list[int], chunks: list[dict], count) -> tuple[list[int], int]:
    """Chunk ids that fit the budget (evaluate.pack, the build_context rule) and the context tokens they take."""
    parts = pack([chunks[ci] for ci in ranked[:60]], CONTEXT_TOKENS)  # 60 chunks >> any 2,000-token context
    return ranked[:len(parts)], count("\n\n".join(parts)) if parts else 0


def score(q: dict, ids: list[int], chunks: list[dict], url_to_doc: dict[str, int]) -> dict:
    gold = {url_to_doc[e["url"]] for e in q["evidence_list"]}
    got = {chunks[ci]["doc_id"] for ci in ids}
    texts = [_squash(chunks[ci]["text"]) for ci in ids]
    facts = [any(_squash(e["fact"]) in t for t in texts) for e in q["evidence_list"]]
    return {"doc_recall": len(gold & got) / len(gold), "all_docs": gold <= got, "hit": any(facts),
            "fact_recall": sum(facts) / len(facts)}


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


def comparison_ids(questions: list[dict]) -> list[int]:
    """The frozen comparison set's answerable questions: the 150 of the 200 Phase 1 questions."""
    return [i for i in sample_dev(questions, 50) if questions[i]["question_type"] != "null_query"]


def tuning_ids(questions: list[dict]) -> list[int]:
    """Every other answerable dev question, in sample_dev's seed-0 order; never overlaps the 200."""
    frozen = set(sample_dev(questions, 50))
    return [i for i in sample_dev(questions, 0) if i not in frozen and questions[i]["question_type"] != "null_query"]


def evaluate_rows(ids, questions, retr: Retriever, url_to_doc, configs: dict[str, Config] | None = None,
                  base: bool = True) -> list[dict]:
    """Per-question parse and retrieval scores; base = the step 1 strategies, configs = extra hybrid variants."""
    chunks, count = retr.chunks, TOKENIZERS["o200k_base"]
    rows = []
    for i in ids:
        q = questions[i]
        parsed = retr.parse(q["query"])
        sims = retr.sims(q["query"])
        by_vec = [int(x) for x in np.argsort(-sims)]
        ranked = retr.ranked(parsed, sims, by_vec) if base else {}
        ranked = {s: ranked[s] for s in STRATEGIES if s in ranked}
        for label, cfg in (configs or {}).items():
            ranked[label] = retr.ranked(parsed, sims, by_vec, cfg)["main"]
        gold_src = {e["source"] for e in q["evidence_list"]}
        row = {"id": i, "type": q["question_type"], "query": q["query"],
               "entities": parsed["entities"], "sources": sorted(parsed["sources"]),
               "dates": [[str(a), str(b)] for a, b in parsed["dates"]],
               "publish_dates": [[str(a), str(b)] for a, b in parsed["publish_dates"]],
               "no_entities": not parsed["entities"], "no_source": not parsed["sources"],
               "source_missed": not gold_src <= parsed["sources"],
               "source_unnamed": any(s not in parsed["sources"] and s.lower() not in q["query"].lower() for s in gold_src),
               "date": date_check(q, parsed["dates"]), "publish_date": date_check(q, parsed["publish_dates"]),
               "gold": sorted({(e["source"], e["published_at"][:10], url_to_doc[e["url"]]) for e in q["evidence_list"]}),
               "strategies": {}}
        for s, r in ranked.items():
            ctx_ids, tok = packed(r, chunks, count)
            row["strategies"][s] = {**score(q, ctx_ids, chunks, url_to_doc), "tokens": tok, "n_chunks": len(ctx_ids),
                                    "candidates": len(r), "docs": sorted({chunks[ci]["doc_id"] for ci in ctx_ids}),
                                    **{f"hits@{k}": hits_at(q, r, chunks, k) for k in HITS_KS}}
        rows.append(row)
    return rows


METRICS = ("doc_recall", "all_docs", "hit", "fact_recall", *(f"hits@{k}" for k in HITS_KS), "tokens", "n_chunks")


def summary(rs: list[dict]) -> dict:
    out = {"n": len(rs), "no_entities": _mean(r["no_entities"] for r in rs),
           "no_source": _mean(r["no_source"] for r in rs), "source_missed": _mean(r["source_missed"] for r in rs),
           "source_parse_fail": _mean(r["source_missed"] and not r["source_unnamed"] for r in rs),
           **{f"date_{v}": _mean(r["date"] == v for r in rs) for v in ("none", "all", "some", "no_gold")},
           **{f"publish_date_{v}": _mean(r["publish_date"] == v for r in rs) for v in ("none", "all", "some", "no_gold")}}
    for s in rs[0]["strategies"]:
        out[s] = {m: _mean(r["strategies"][s][m] for r in rs) for m in METRICS}
    return out


def by_type(rows: list[dict]) -> dict:
    return {t: summary([r for r in rows if r["type"] == t]) for t in sorted({r["type"] for r in rows})} | {"all": summary(rows)}


def paired(rows: list[dict], a: str, b: str, m: str) -> dict:
    """Questions where only a / only b has metric m, exact McNemar p."""
    x = sum(r["strategies"][a][m] and not r["strategies"][b][m] for r in rows)
    y = sum(r["strategies"][b][m] and not r["strategies"][a][m] for r in rows)
    return {"only_" + a: x, "only_" + b: y, "p": round(mcnemar_p(x, y), 4)}


def print_table(bt: dict, strategies: list[str]):
    print(f"{'type':<18}{'strategy':<34}{'docRec':>8}{'allDocs':>8}{'factRec':>8}{'Hits@ctx':>9}{'Hits@4':>8}{'Hits@10':>8}{'tokens':>8}")
    for t, m in bt.items():
        for s in strategies:
            x = m[s]
            print(f"{t:<18}{s:<34}{x['doc_recall']:>8.1%}{x['all_docs']:>8.1%}{x['fact_recall']:>8.1%}{x['hit']:>9.1%}{x['hits@4']:>8.1%}"
                  f"{x['hits@10']:>8.1%}{x['tokens']:>8.0f}")


def setup():
    questions, corpus = load_multihop_questions(), load_multihop_corpus()
    url_to_doc = {d["url"]: i for i, d in enumerate(corpus)}
    return questions, url_to_doc, Retriever(corpus, vector.VectorIndex(corpus))


def feasibility():
    questions, url_to_doc, retr = setup()
    rows = evaluate_rows(comparison_ids(questions), questions, retr, url_to_doc)
    bt = by_type(rows)
    types = sorted({r["type"] for r in rows})
    hv = [r["strategies"]["hybrid"]["doc_recall"] - r["strategies"]["vector"]["doc_recall"] for r in rows]
    tests = {f"{a}_vs_vector": {t: {m: paired([r for r in rows if t == "all" or r["type"] == t], a, "vector", m)
                                    for m in ("all_docs", "hit")} for t in [*types, "all"]}
             for a in ("hybrid", "meta")}
    tests["hybrid_vs_meta"] = {"all": {m: paired(rows, "hybrid", "meta", m) for m in ("all_docs", "hit")}}
    out = {"split": "dev", "questions": "Phase 1 sample (sample_dev per_type=50, seed 0), null questions left out",
           "n": len(rows), "llm_calls": 0, "code_commit": code_commit(), "retrieval": RETRIEVAL, "context_token_budget": CONTEXT_TOKENS, "vector_k": RETRIEVE_K,
           "chunks": len(retr.chunks), "entities": len(retr.entities), "entities_with_mentions": len(retr.ment),
           "claims_file": str(CLAIMS_FILE), "fuzzy_min": FUZZY_MIN,
           "hybrid_vs_vector_doc_recall": {"better": sum(d > 0 for d in hv), "worse": sum(d < 0 for d in hv),
                                            "same": sum(d == 0 for d in hv)},
           "paired_tests": tests, "by_type": bt, "rows": rows}
    (RESULTS_DIR / "phase3_retrieval_feasibility.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(f"{len(retr.entities)} entity names, {len(retr.ment)} found in {len(retr.chunks)} chunks; {len(rows)} questions")
    print_table(bt, STRATEGIES)
    for t, m in bt.items():
        print(f"{t:<18}no entities {m['no_entities']:.1%}, no source {m['no_source']:.1%}, gold source missed "
              f"{m['source_missed']:.1%}, no date {m['date_none']:.1%}, date misses all gold {m['date_no_gold']:.1%}")
    print("hybrid vs vector doc recall per question:", out["hybrid_vs_vector_doc_recall"])
    print(json.dumps(tests, indent=1))


# Grids (step 3). Selection on the tuning set, primary: fact recall (share of gold evidence sentences inside the
# context), then all-docs, then Hits@ctx. A first pass selected on all-docs; it picked cap=1, which raised all-docs
# by putting one chunk of many articles in context while lowering fact recall, so the primary rule was changed to
# fact recall before the 150 were looked at. The all-docs pick is kept as a declared alternative.
CAPS = [1, 2, 3, 4, 6]
DATE_BOOSTS = [0.5, 1, 2, 4]
IDF_POWERS = [0.5, 1, 2]


def _key(m: dict) -> tuple:
    return (round(m["fact_recall"], 6), round(m["all_docs"], 6), round(m["hit"], 6))


def _key_all_docs(m: dict) -> tuple:
    return (round(m["all_docs"], 6), round(m["doc_recall"], 6), round(m["hit"], 6))


def tune():
    questions, url_to_doc, retr = setup()
    ids = tuning_ids(questions)
    grid = {"as_built": Config()}
    grid |= {f"cap{c}": Config(cap=c) for c in CAPS}
    grid |= {f"boost{b:g}": Config(dates="boost", date_boost=b) for b in DATE_BOOSTS}
    grid |= {f"cap{c}_boost{b:g}": Config(cap=c, dates="boost", date_boost=b) for c, b in itertools.product(CAPS, DATE_BOOSTS)}
    grid |= {f"idf{a:g}": Config(idf=a) for a in IDF_POWERS}
    grid |= {f"cap{c}_boost{b:g}_idf{a:g}": Config(cap=c, dates="boost", date_boost=b, idf=a)
             for c, b, a in itertools.product(CAPS, DATE_BOOSTS, IDF_POWERS)}
    rows = evaluate_rows(ids, questions, retr, url_to_doc, grid)
    allm = summary(rows)
    by = by_type(rows)

    def best(prefix_filter, key=_key):
        names = [n for n in grid if prefix_filter(n)]
        return max(names, key=lambda n: key(allm[n]))

    groups = {"cap": lambda n: n.startswith("cap") and "_" not in n, "boost": lambda n: n.startswith("boost"),
              "cap+boost": lambda n: n.startswith("cap") and n.count("_") == 1, "idf": lambda n: n.startswith("idf"),
              "cap+boost+idf": lambda n: n.count("_") == 2}
    picks = {g: best(f) for g, f in groups.items()}
    picks_all_docs = {g: best(f, _key_all_docs) for g, f in groups.items()}
    overall = max(["as_built", *picks.values()], key=lambda n: _key(allm[n]))
    overall_all_docs = max(["as_built", *picks_all_docs.values()], key=lambda n: _key_all_docs(allm[n]))
    out = {"split": "dev", "set": "tuning: answerable dev questions not in the 200 (sample_dev seed-0 order)",
           "n": len(rows), "ids": ids, "llm_calls": 0, "code_commit": code_commit(), "retrieval": RETRIEVAL,
           "selection": "fact_recall, then all_docs, then Hits@ctx (alternative: all_docs, then doc_recall, then Hits@ctx)",
           "configs": {n: asdict(c) for n, c in grid.items()}, "picks": picks, "best": overall,
           "best_config": asdict(grid[overall]), "picks_all_docs": picks_all_docs, "best_all_docs": overall_all_docs,
           "best_all_docs_config": asdict(grid[overall_all_docs]),
           "provisional": "idf is retuned after entity resolution",
           "by_type": {t: {k: v for k, v in m.items()} for t, m in by.items()},
           "parse_rates": {k: v for k, v in allm.items() if not isinstance(v, dict)}}
    (RESULTS_DIR / "phase3_tuning.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(f"tuning set n={len(rows)} ({', '.join(f'{t} {m['n']}' for t, m in by.items() if t != 'all')})")
    shown = sorted(set(picks.values()) | set(picks_all_docs.values()) - {"as_built"}, key=list(grid).index)
    print_table({"all": allm}, ["vector", "meta", "as_built", *shown])
    for g, names in [("cap", [f"cap{c}" for c in CAPS]), ("boost", [f"boost{b:g}" for b in DATE_BOOSTS]),
                     ("idf", [f"idf{a:g}" for a in IDF_POWERS])]:
        print(g, {n: f"all {allm[n]['all_docs']:.3f} doc {allm[n]['doc_recall']:.3f} fact {allm[n]['fact_recall']:.3f} hit {allm[n]['hit']:.3f}" for n in names})
    print("combined, top 8 by fact recall:")
    for n in sorted(grid, key=lambda n: -allm[n]["fact_recall"])[:8]:
        x = allm[n]
        print(f"  {n:<22} all {x['all_docs']:.3f} doc {x['doc_recall']:.3f} fact {x['fact_recall']:.3f} hit {x['hit']:.3f}")
    print("picks (fact recall)", picks, "best", overall)
    print("picks (all docs)", picks_all_docs, "best", overall_all_docs)


def final():
    tuned = json.loads((RESULTS_DIR / "phase3_tuning.json").read_text(encoding="utf-8"))
    cfg, alt = Config(**tuned["best_config"]), Config(**tuned["best_all_docs_config"])
    questions, url_to_doc, retr = setup()
    rows = evaluate_rows(comparison_ids(questions), questions, retr, url_to_doc, {"best": cfg, "alt_all_docs": alt})
    bt = by_type(rows)
    types = sorted({r["type"] for r in rows})
    tests = {f"{a}_vs_{b}": {t: {m: paired([r for r in rows if t == "all" or r["type"] == t], a, b, m)
                                 for m in ("all_docs", "hit")} for t in [*types, "all"]}
             for a in ("best", "alt_all_docs") for b in ("vector", "hybrid")}
    for a in ("best", "alt_all_docs"):  # fact recall is a share per question: count questions higher / lower
        for b in ("vector", "hybrid"):
            d = [r["strategies"][a]["fact_recall"] - r["strategies"][b]["fact_recall"] for r in rows]
            tests[f"{a}_vs_{b}"]["all"]["fact_recall_higher_lower"] = [sum(x > 0 for x in d), sum(x < 0 for x in d)]
    out = {"split": "dev", "questions": "the 150 answerable comparison questions", "n": len(rows), "llm_calls": 0, "code_commit": code_commit(), "retrieval": RETRIEVAL,
           "best": tuned["best"], "best_config": asdict(cfg), "label": cfg.label(), "provisional": bool(cfg.idf),
           "alt_all_docs": tuned["best_all_docs"], "alt_all_docs_config": asdict(alt), "alt_label": alt.label(),
           "paired_tests": tests, "by_type": bt, "rows": rows}
    (RESULTS_DIR / "phase3_retrieval_final.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(f"best on tuning: {tuned['best']} = {cfg.label()}; all-docs alternative: {tuned['best_all_docs']} = {alt.label()}")
    print_table(bt, [*STRATEGIES, "best", "alt_all_docs"])
    print(json.dumps(tests, indent=1))


def mcnemar_p(b: int, c: int) -> float:
    """Exact two-sided McNemar (same as scripts/compare_runs.py)."""
    n = b + c
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0


def _mean(xs) -> float:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


# Step 5 grid: two-stage retrieval (candidate articles, then their most question-similar chunks).
TWOSTAGE_ARTICLES = [2, 3, 4, 5, 6, 8, 10, 12, 16, 24, 0]  # 10+ added: the grid peaked at its edge twice; 0 = all
TWOSTAGE_PER_ARTICLE = [1, 2, 3, 4, 6, 8]


def tune_grid(grid: dict[str, Config], out_path, rows_fn=None, note: str = "") -> dict:
    """Score every config on the tuning set (answerable dev questions outside the 200), pick by fact recall then
    all-docs then Hits@ctx, write out_path. rows_fn(ids, questions, retr, url_to_doc, grid) may replace
    evaluate_rows (decomposition)."""
    questions, url_to_doc, retr = setup()
    ids = tuning_ids(questions)
    rows = (rows_fn or evaluate_rows)(ids, questions, retr, url_to_doc, grid)
    by = by_type(rows)
    best = max(grid, key=lambda n: _key(by["all"][n]))
    out = {"split": "dev", "set": "tuning: answerable dev questions not in the 200 (sample_dev seed-0 order)",
           "n": len(rows), "ids": ids, "llm_calls": 0, "code_commit": code_commit(), "retrieval": RETRIEVAL,
           "selection": "fact_recall, then all_docs, then Hits@ctx", "note": note,
           "configs": {n: asdict(c) for n, c in grid.items()}, "best": best, "best_config": asdict(grid[best]),
           "by_type": by, "rows": rows}
    out_path.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    shown = [s for s in ("vector", "meta", "hybrid") if s in by["all"]] + sorted(grid, key=lambda n: -by["all"][n]["fact_recall"])[:6]
    print(f"tuning set n={len(rows)}; best {best} = {grid[best].label()}")
    print_table({"all": by["all"]}, list(dict.fromkeys(shown)))
    return out


def final_check(cfgs: dict[str, Config], out_path, rows_fn=None, extra: dict | None = None) -> dict:
    """Run tuned configs once on the 150; same table as step 1 plus paired tests vs vector and hybrid."""
    questions, url_to_doc, retr = setup()
    rows = (rows_fn or evaluate_rows)(comparison_ids(questions), questions, retr, url_to_doc, cfgs)
    bt = by_type(rows)
    types = sorted({r["type"] for r in rows})
    tests = {}
    for a in cfgs:
        for b in ("vector", "hybrid"):
            t = {ty: {m: paired([r for r in rows if ty == "all" or r["type"] == ty], a, b, m) for m in ("all_docs", "hit")}
                 for ty in [*types, "all"]}
            d = [r["strategies"][a]["fact_recall"] - r["strategies"][b]["fact_recall"] for r in rows]
            t["all"]["fact_recall_higher_lower"] = [sum(x > 0 for x in d), sum(x < 0 for x in d)]
            tests[f"{a}_vs_{b}"] = t
    out = {"split": "dev", "questions": "the 150 answerable comparison questions", "n": len(rows), "llm_calls": 0,
           "code_commit": code_commit(), "retrieval": RETRIEVAL, "configs": {n: asdict(c) for n, c in cfgs.items()},
           **(extra or {}), "paired_tests": tests, "by_type": bt, "rows": rows}
    out_path.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print_table(bt, [*STRATEGIES, *cfgs])
    print(json.dumps({k: v["all"] for k, v in tests.items()}, indent=1))
    return out


def tune_twostage():
    grid = {f"twostage_a{a}_c{c}": Config(mode="twostage", articles=a, per_article=c)
            for a, c in itertools.product(TWOSTAGE_ARTICLES, TWOSTAGE_PER_ARTICLE)}
    tune_grid(grid, TWOSTAGE_FILE)


def final_twostage():
    cfg = tuned_config(TWOSTAGE_FILE)
    final_check({"twostage": cfg}, RESULTS_DIR / "phase3_twostage_final.json", extra={"label": cfg.label()})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for flag in ("--tune", "--final", "--tune-twostage", "--final-twostage"):
        ap.add_argument(flag, action="store_true")
    a = ap.parse_args()
    (tune if a.tune else final if a.final else tune_twostage if a.tune_twostage
     else final_twostage if a.final_twostage else feasibility)()
