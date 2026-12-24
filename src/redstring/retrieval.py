"""Phase 3 selected retrieval, shared by the package and the benchmark code: sub-query source/date parsing, the
'meta' ranking (vector order, chunks passing the source/date filter first) and the even budget split across
sub-queries with a vector fill."""
import re
from collections import defaultdict
from datetime import date, timedelta

from redstring.answer import CONTEXT_TOKENS, pack as label_pack

_WORD = re.compile(r"[a-z0-9]+")
SUB_K = 60  # candidates per sub-query before packing; far more than fit in its share of the budget


def norm(s: str) -> str:
    """Lowercase words; possessive 's and a leading 'the' dropped; punctuation becomes a word break."""
    words = _WORD.findall(s.lower().replace("’", "'").replace("'s ", " ").removesuffix("'s"))
    return " ".join(words[1:] if words[:1] == ["the"] and len(words) > 1 else words)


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


def publish_windows(dates: list) -> tuple[list, list]:
    """(publish-date windows, unparseable values) of a sub-query's dates. Days ±1 (UTC publish times), months whole,
    ranges as given; content dates are ignored."""
    out, bad = [], []
    for d in dates or []:
        if not isinstance(d, dict) or d.get("kind") != "publish":
            continue
        v = str(d.get("value", ""))
        try:
            if ".." in v:
                lo, hi = (date.fromisoformat(x.strip()) for x in v.split("..", 1))
                out.append((lo - timedelta(days=1), hi + timedelta(days=1)))
            elif len(v) == 7:
                y, m = int(v[:4]), int(v[5:7])
                out.append((date(y, m, 1), date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)))
            else:
                x = date.fromisoformat(v)
                out.append((x - timedelta(days=1), x + timedelta(days=1)))
        except ValueError:
            bad.append(v)
    return out, bad


RRF_K, RRF_DEPTH = 60, 200  # fixed before any run (docs/v0.5.0_design.md A1); never tuned


def fuse(by_vec: list[int], by_kw: list[int]) -> list[int]:
    """Reciprocal rank fusion of the vector order and the BM25 order: sum of 1 / (RRF_K + rank) over the top RRF_DEPTH
    of each, ties in vector order, then the rest of the vector order (a full ranking, so filters still see every
    chunk)."""
    score: dict[int, float] = defaultdict(float)
    for order in (by_vec, by_kw):
        for r, ci in enumerate(order[:RRF_DEPTH]):
            score[ci] += 1 / (RRF_K + r)
    pos = {ci: i for i, ci in enumerate(by_vec)}
    top = sorted(score, key=lambda ci: (-score[ci], pos[ci]))
    return top + [ci for ci in by_vec if ci not in score]


def meta_rank(by_vec: list[int], keep, active: bool) -> list[int]:
    """Vector order with the chunks that pass the source/date filter (`keep`) first. Not `active` (nothing parsed)
    or nothing passing: plain vector order."""
    meta = [ci for ci in by_vec if keep(ci)] if active else []
    return meta + [ci for ci in by_vec if not meta or not keep(ci)]


def merged_ranking(subs: list[dict], by_vec: list[int], rank_sub, chunks: list[dict], budget: int = CONTEXT_TOKENS,
                   pack=label_pack) -> list[int]:
    """Chunk ids: each sub-query's ranking (`rank_sub(sub)`) packed into budget / n tokens, chunks already taken
    skipped, in sub-query order; then the whole question's vector order (`by_vec`) as fill."""
    share = budget // len(subs)
    chosen: list[int] = []
    for sub in subs:
        taken = set(chosen)
        cand = [ci for ci in rank_sub(sub) if ci not in taken][:SUB_K]
        chosen += cand[:len(pack([chunks[ci] for ci in cand], share))]
    seen = set(chosen)
    return chosen + [ci for ci in by_vec if ci not in seen]
