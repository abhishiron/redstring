"""Chunkers. "words-v1" is the Phases 1-4 word window (100 words, 20 overlap), unchanged. "sentences-v2" (Phase 5)
never cuts inside a sentence, bullet, heading or table row, overlaps by the last whole unit, and repeats a table's
header row above rows that are chunked away from it.

A chunker returns (text, char_start, char_end, heading) per chunk. For sentences-v2 the text is the body slice
[char_start:char_end] as written (line breaks kept), preceded by the table header lines when the chunk holds rows but
not the header; heading is the section heading above the chunk, used only in the embedded text."""
import re

from redstring import vector

CHUNKERS = ("words-v1", "sentences-v2")
DEFAULT = "words-v1"
MAX_WORDS, LONG_UNIT, MAX_OVERLAP = 100, 150, 50
_LINE = re.compile(r"^.*$", re.M)  # one match per line ([^\n]* also matches empty at each newline)
_SENT = re.compile(r"(?<=[.!?])[\"'”’)\]*]*\s+(?=[A-Z0-9\"“(\[*])")
_WORDS = re.compile(r"\w[\w'’.,%-]*")  # table pipes and rules are not words
_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s")
_RULE = re.compile(r"\s*\|?[\s:|-]+\|?\s*")


def chunk(body: str, chunker: str = DEFAULT) -> list[tuple[str, int, int, str | None]]:
    if chunker == "words-v1":
        return [(t, s, e, None) for t, s, e in vector.windows(body)]
    if chunker == "sentences-v2":
        return sentence_chunks(body)
    raise ValueError(f"chunker must be one of {CHUNKERS}")


def _units(body: str):
    """(start, end, kind, words, heading, table_head) for each heading, item, table row and sentence."""
    heading, head = None, None
    for m in _LINE.finditer(body):
        line, s = m.group(), m.start()
        st = line.strip()
        if not st:
            head = None
            continue
        lead = len(line) - len(line.lstrip())
        s0, e0 = s + lead, s + len(line.rstrip())
        if st.startswith("#"):
            heading, head = st.lstrip("#").strip(), None
            yield s0, e0, "heading", len(_WORDS.findall(st)), heading, None
        elif st.startswith("|"):
            if head is None:
                head = [(s0, e0)]
                yield s0, e0, "table_head", len(_WORDS.findall(st)), heading, None
            elif len(head) == 1 and _RULE.fullmatch(st):
                head.append((s0, e0))
                yield s0, e0, "table_head", 0, heading, None
            else:
                yield s0, e0, "row", len(_WORDS.findall(st)), heading, tuple(head)
        elif _ITEM.match(line):
            head = None
            yield s0, e0, "item", len(_WORDS.findall(st)), heading, None
        else:
            head = None
            pos = s0
            for sm in _SENT.finditer(body, s0, e0):
                yield pos, sm.start(), "sent", len(_WORDS.findall(body[pos:sm.start()])), heading, None
                pos = sm.end()
            yield pos, e0, "sent", len(_WORDS.findall(body[pos:e0])), heading, None


def sentence_chunks(body: str) -> list[tuple[str, int, int, str | None]]:
    out: list = []

    def emit(units):
        start, end = units[0][0], units[-1][1]
        text = body[start:end]
        heads = {u[5] for u in units if u[2] == "row" and u[5] and u[5][0][0] < start}
        if heads:  # rows without their header: repeat it above them
            text = "\n".join(body[a:b] for a, b in sorted(heads)[0]) + "\n" + text
        first = units[0]
        out.append((text, start, end, first[4] if first[2] != "heading" else None))

    cur, words, fresh = [], 0, 0
    for u in _units(body):
        if u[3] > LONG_UNIT:  # one very long sentence or line: word windows, as words-v1
            if fresh:
                emit(cur)
            cur, words, fresh = [], 0, 0
            for t, s, e in vector.windows(body[u[0]:u[1]]):
                out.append((t, u[0] + s, u[0] + e, u[4]))
            continue
        if fresh and words + u[3] > MAX_WORDS:
            emit(cur)
            last = cur[-1]
            cur = [last] if last[2] in ("sent", "item", "row") and last[3] <= MAX_OVERLAP else []
            words, fresh = sum(x[3] for x in cur), 0
        cur.append(u)
        words += u[3]
        fresh += 1
    if fresh:
        emit(cur)
    return out
