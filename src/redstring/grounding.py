"""Grounding: a claim is kept only if its evidence is a verbatim span of the source and both entities are near it."""
import json
import logging
import re
from pathlib import Path

from redstring.claims import Claim, Evidence, text_hash
from redstring.schema import Schema

log = logging.getLogger(__name__)
_WS = re.compile(r"\s+")
_SENT_END = re.compile(r"(?<=[.!?])[\"'”’)\]]*\s+|\n+")


def _squash(text: str) -> tuple[str, list[int]]:
    """Text with every whitespace run collapsed to one space, and each kept char's index in the original."""
    out, idx, prev_ws = [], [], False
    for i, ch in enumerate(text):
        if ch.isspace():
            if not prev_ws:
                out.append(" ")
                idx.append(i)
            prev_ws = True
        else:
            out.append(ch)
            idx.append(i)
            prev_ws = False
    return "".join(out), idx


def find_span(text: str, quote: str, lo: int = 0, hi: int | None = None) -> tuple[int, int] | None:
    """Offsets of the first whitespace-insensitive exact match of quote in text[lo:hi], or None."""
    hi = len(text) if hi is None else hi
    q = _WS.sub(" ", quote).strip()
    if not q:
        return None
    flat, idx = _squash(text[lo:hi])
    pos = flat.find(q)
    if pos < 0:
        return None
    return lo + idx[pos], lo + idx[pos + len(q) - 1] + 1


def evidence_for(doc_id: str, text: str, quote: str, lo: int = 0, hi: int | None = None) -> Evidence | None:
    span = find_span(text, quote, lo, hi)
    if span is None:
        return None
    s, e = span
    return Evidence(doc_id=doc_id, start=s, end=e, sha256=text_hash(text[s:e]), text=text[s:e])


def context_window(text: str, start: int, end: int) -> str:
    """The span plus one whole sentence before and one after it."""
    bounds = [0] + [m.end() for m in _SENT_END.finditer(text)] + [len(text)]
    first = max(i for i, b in enumerate(bounds) if b <= start)
    last = min(i for i, b in enumerate(bounds) if b >= end)
    return text[bounds[max(first - 1, 0)]:bounds[min(last + 1, len(bounds) - 1)]]


def _mentions(names: list[str], window: str) -> bool:
    w = _WS.sub(" ", window).casefold()
    for n in names:
        n = _WS.sub(" ", n).strip().casefold()
        if n and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", w):
            return True
    return False


def check(claim: Claim, text: str, schema: Schema | None = None) -> str | None:
    """Reason to reject the claim against its source text, or None if it is grounded."""
    ev = claim.evidence
    if ev.end > len(text) or _WS.sub(" ", text[ev.start:ev.end]) != _WS.sub(" ", ev.text):
        return "span_mismatch"
    if schema is not None and (reason := schema.check(claim)):
        return reason
    window = context_window(text, ev.start, ev.end)
    if not _mentions(claim.subject.names(), window):
        return "subject_not_in_context"
    if not _mentions(claim.object.names(), window):
        return "object_not_in_context"
    return None


def partition(claims: list[Claim], texts: dict[str, str], schema: Schema | None = None,
              log_path: Path | None = None) -> tuple[list[Claim], list[dict]]:
    """Split claims into kept and rejected; every rejection is logged with its reason (and appended to log_path)."""
    kept, rejected = [], []
    for c in claims:
        text = texts.get(c.evidence.doc_id)
        reason = "unknown_document" if text is None else check(c, text, schema)
        if reason is None:
            kept.append(c)
            continue
        row = {"reason": reason, "claim_id": c.id, "claim": c.model_dump()}
        rejected.append(row)
        log.info("rejected claim %s: %s", c.id, reason)
    if log_path and rejected:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rejected)
    return kept, rejected
