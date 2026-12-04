"""Grounding: evidence is a span of whole source sentences chosen by id (built in code, never quoted by the model);
a claim is kept only if one entity is named in it and the other in the document, and a stated/reported claim names its speaker in it."""
import json
import logging
import re
from pathlib import Path

from redstring.claims import Claim, Entity, Evidence, text_hash
from redstring.schema import Schema

log = logging.getLogger(__name__)
_WS = re.compile(r"\s+")
_PUNCT = re.compile(r"\s*([^\w\s])\s*")


def squash(s: str) -> str:
    """Whitespace collapsed and dropped around punctuation, so tokenised text ("October 4 , 1824", "Zelda : The")
    matches the model's written form ("October 4, 1824")."""
    return _PUNCT.sub(r"\1", _WS.sub(" ", s)).strip()


# Sentence end: .!? (+ closing quotes/brackets) + whitespace, or a newline. Not after an initial ("U.S.", "J.")
# or a common abbreviation ("Mr.", "Inc.").
_SENT_END = re.compile(r"(?<!\b[A-Z]\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bSt\.)(?<!\bJr\.)(?<!\bSr\.)(?<!\bvs\.)"
                       r"(?<!\bMrs\.)(?<!\bInc\.)(?<!\bLtd\.)(?<!\bCo\.)(?<!\bNo\.)(?<=[.!?])[\"'”’)\]]*\s+|\n+")


def sentence_spans(text: str, lo: int = 0, hi: int | None = None) -> list[tuple[int, int]]:
    """(start, end) of each sentence in text[lo:hi], whitespace trimmed. Splits at .!? + space and at newlines."""
    hi = len(text) if hi is None else hi
    cuts = [lo] + [m.end() for m in _SENT_END.finditer(text, lo, hi)] + [hi]
    out = []
    for a, b in zip(cuts, cuts[1:]):
        while a < b and text[a].isspace():
            a += 1
        while b > a and text[b - 1].isspace():
            b -= 1
        if a < b:
            out.append((a, b))
    return out


def evidence_at(doc_id: str, text: str, start: int, end: int) -> Evidence:
    """Evidence for text[start:end]: offsets, text and hash all built here, never copied from a model reply."""
    return Evidence(doc_id=doc_id, start=start, end=end, sha256=text_hash(text[start:end]), text=text[start:end])


def context_window(text: str, start: int, end: int) -> str:
    """The span plus one whole sentence before and one after it."""
    bounds = [0] + [m.end() for m in _SENT_END.finditer(text)] + [len(text)]
    first = max(i for i, b in enumerate(bounds) if b <= start)
    last = min(i for i, b in enumerate(bounds) if b >= end)
    return text[bounds[max(first - 1, 0)]:bounds[min(last + 1, len(bounds) - 1)]]


def _mentions(names: list[str], window: str, exact: list[str] = ()) -> bool:
    """Whole-word match of any name (case-insensitive) or any `exact` form (case-sensitive) in the window, both
    squashed."""
    w = squash(window)
    for n, flags in [(n, re.I) for n in names] + [(n, 0) for n in exact]:
        n = squash(n)
        # word boundary only at a word-character edge: squash glues "worth $68.7" into "worth$68.7"
        lb, la = ("(?<!\\w)" if n[:1].isalnum() else ""), ("(?!\\w)" if n[-1:].isalnum() else "")
        if n and re.search(lb + re.escape(n) + la, w, flags):
            return True
    return False


def _found(e: Entity, window: str) -> bool:
    """Name or alias in the window; for a person also the first or last name alone, case-sensitive so "Will" Smith
    is not found in "will" (news refers back to "Pichai", "Jada")."""
    words = e.name.split()
    parts = [p for p in (words[0], words[-1]) if p[:1].isupper()] if e.type == "person" and len(words) > 1 else []
    return _mentions(e.names(), window, parts)


# A said/reported claim must show who says it; without a cue the sentence is the writer's voice, not the subject's.
ATTRIBUTED = {"stated", "reported"}
GROUNDED_PROPERTIES = ("amount", "date", "role")  # copied "as written", so they must appear in the evidence sentences
_ATTRIBUTION = re.compile(
    r"\b(?:said|says|say|saying|told|tells|stated|states|statement|according to|claimed|claims|argued|argues|"
    r"believes?|believed|wrote|writes|added|adds|noted|notes|explained|insisted|warned|announced|reported|reports|"
    r"reporting|confirmed|denied|denies|acknowledged|admitted|called|described|testified|tweeted|"
    r"interview|spokesperson|spokesman|spokeswoman)\b|(?-i:\bper\s+[A-Z])|[\"“”]", re.I)  # "per The Information"


def check(claim: Claim, text: str, schema: Schema | None = None) -> str | None:
    """Reason to reject the claim against its source text, or None if it is grounded.
    Order: span integrity, schema type rules, then entity presence and attribution."""
    ev = claim.evidence
    if ev.end > len(text) or _WS.sub(" ", text[ev.start:ev.end]) != _WS.sub(" ", ev.text):
        return "span_mismatch"
    if schema is not None and (reason := schema.check(claim)):
        return reason
    if claim.relation in ATTRIBUTED:
        if not _found(claim.subject, ev.text):
            return "speaker_not_in_evidence"
        if not _ATTRIBUTION.search(ev.text):
            return "no_attribution_cue"
        if not str(claim.properties.get("content", "")).strip():
            return "content_missing"  # "X has spoken out about Y" without what was said is no usable claim
    if (schema.grounding if schema is not None else "loose") == "strict":
        # news: both entities in the evidence or the sentence just before or after, so a list line that names
        # only the services ("Rentable on Amazon, Vudu, YouTube") cannot carry a title from further up
        window = context_window(text, ev.start, ev.end)
        if not _found(claim.subject, window):
            return "subject_not_in_context"
        if not _found(claim.object, window):
            return "object_not_in_context"
    # loose (Re-DocRED): one entity in the evidence, the other anywhere in the document (document-level facts:
    # "Ganddal ... Norway" with Norway named three sentences on).
    elif not (_found(claim.subject, ev.text) or _found(claim.object, ev.text)):
        return "no_entity_in_evidence"
    if not _found(claim.subject, text):
        return "subject_not_in_document"
    if not _found(claim.object, text):
        return "object_not_in_document"
    for key in GROUNDED_PROPERTIES:  # an amount or date from another sentence would put a wrong number on the edge
        if isinstance(v := claim.properties.get(key), str) and not _mentions([v], ev.text):
            return f"property_not_in_evidence:{key}"
    return None


def grounding_distance(claim: Claim, text: str) -> str:
    """same_sentence: both entities named in the evidence; adjacent: one only in the sentence just before or after;
    document: one only elsewhere in the document. For a kept claim (both are in the document)."""
    ev = claim.evidence
    if _found(claim.subject, ev.text) and _found(claim.object, ev.text):
        return "same_sentence"
    window = context_window(text, ev.start, ev.end)
    if _found(claim.subject, window) and _found(claim.object, window):
        return "adjacent"
    return "document"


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
