"""Rule-based evidence grade: sufficient / weak / missing, from the packed passages and the question alone (Phase 5
Part 2 Step 3, design docs/phase5_part2_steps23_design.md section 4). No LLM call; it changes nothing, it reports.

Signals: how many of the question's key items (names, numbers, dates, quoted phrases, as `verify.key_items` reads
them) occur in a packed passage; how many independent documents hold one; and whether the question names a date
later than every passage (the `temporal_note` comparison). Thresholds are fixed by definition (half of what the
question names is absent; anything absent; a single source), not fitted.
"""
from datetime import date

from redstring import verify
from redstring.decompose import sub_dates

MISSING_BELOW = 0.5  # coverage under this -> missing
SUFFICIENT_AT = 1.0  # every key item found
MIN_SOURCES = 2  # a single source never makes evidence sufficient


def _day(d) -> date | None:
    try:
        return date.fromisoformat(str(d)[:10]) if d else None
    except ValueError:
        return None


def grade(question: str, parts: list[str], passages: list[dict], subs: list[dict] | None,
          corpus_range: tuple[str, str] | None, names: set[str]) -> dict:
    k = verify.key_items(question, names)
    items = list(dict.fromkeys(k["numbers"] + k["names"] + k["dates"] + k["quotes"]))
    support = verify.parse_parts(parts)  # same matching text as the citation check: header + passage
    found = [it for it in items if any(verify._has(t, it) for t in support.values())]
    holders = [n for n, t in support.items() if any(verify._has(t, it) for it in items)]
    counted = holders if items else list(support)  # no key items: every packed passage counts as a source
    groups = set()
    for n in counted:
        p = passages[n - 1] if 0 < n <= len(passages) else {}
        # two documents with the same source metadata and the same written date count as one
        groups.add((p.get("source"), str(p.get("date"))[:10]) if p.get("source") and p.get("date") else p.get("path"))
    days = [d for d in (_day(p.get("date")) for p in passages) if d]
    year = int(corpus_range[1][:4]) if corpus_range and corpus_range[1] else None
    later = [d for d in sub_dates(subs, year) if days and d > max(days)]
    coverage = round(len(found) / len(items), 4) if items else None
    sources = len(groups)
    reasons = []
    if coverage is None:
        g = "weak" if sources < MIN_SOURCES else "sufficient"
        reasons.append("no_key_items")
        if sources < MIN_SOURCES:
            reasons.append("single_source")
    else:
        if coverage < MISSING_BELOW:
            reasons.append("coverage_below_half")
        if not holders:
            reasons.append("no_passage_with_key_item")
        if later:
            reasons.append("question_date_after_evidence")
        if reasons:
            g = "missing"
        else:
            if coverage < SUFFICIENT_AT:
                reasons.append("key_item_missing")
            if sources < MIN_SOURCES:
                reasons.append("single_source")
            g = "weak" if reasons else "sufficient"
    return {"grade": g, "reasons": reasons,
            "signals": {"key_items": items, "found": found, "coverage": coverage, "independent_sources": sources,
                        "question_dates_after_evidence": [d.isoformat() for d in later],
                        "latest_passage_date": max(days).isoformat() if days else None,
                        "conflicts": "not_used", "extraction_confidence": "unavailable"}}
