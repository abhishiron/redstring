"""Extraction chunks with character offsets into the original text, a cheap skip check, and packing into calls."""
import re

import tiktoken

from redstring.claims import text_hash

CHUNK_TOKENS = 350  # target chunk size; a single longer sentence becomes its own chunk
PACK_TOKENS = 1200  # chunk text per extraction call; the fixed prompt is paid once per pack
_ENC = tiktoken.get_encoding("o200k_base")
_PARA = re.compile(r"[^\n]+")
_SENT = re.compile(r"[^.!?]+(?:[.!?]+[\"'”’)\]]*|$)\s*")
_BOILERPLATE = re.compile(
    r"table of contents|sign up for|subscribe|newsletter|advertisement|all rights reserved|cookie|"
    r"affiliate (?:link|commission)|we may earn|follow us on|read more:|click here|terms of (?:use|service)|"
    r"privacy policy|getty images|image credit|photo by", re.I)
_NAME = re.compile(r"(?<![.!?]\s)(?<!^)\b[A-Z][\w&'’.-]*[a-zA-Z0-9]")  # capitalised word not at a sentence start


def n_tokens(text: str) -> int:
    return len(_ENC.encode(text))


def _is_boilerplate(text: str) -> bool:
    return len(_BOILERPLATE.findall(text)) * 25 >= len(text.split())  # a phrase per 25 words or more


def _pieces(text: str):
    """(start, end, boilerplate) of paragraphs; paragraphs over CHUNK_TOKENS are cut at sentence ends."""
    for p in _PARA.finditer(text):
        if n_tokens(p[0]) <= CHUNK_TOKENS:
            yield p.start(), p.end(), _is_boilerplate(p[0])
            continue
        for s in _SENT.finditer(p[0]):
            if s[0].strip():
                yield p.start() + s.start(), p.start() + s.end(), False


def chunk_text(doc_id: str, text: str) -> list[dict]:
    """Consecutive paragraphs/sentences merged up to CHUNK_TOKENS; a boilerplate paragraph (newsletter box, credits)
    becomes its own chunk so skipping it drops nothing else. text[start:end] == chunk['text']."""
    chunks, cur, cur_tok = [], None, 0
    for s, e, boiler in _pieces(text):
        tok = n_tokens(text[s:e])
        if boiler:
            if cur is not None:
                chunks.append(cur)
            chunks.append([s, e])
            cur = None
            continue
        if cur is not None and cur_tok + tok > CHUNK_TOKENS:
            chunks.append(cur)
            cur = None
        if cur is None:
            cur, cur_tok = [s, e], 0
        cur[1] = e
        cur_tok += tok
    if cur is not None:
        chunks.append(cur)
    out = []
    for s, e in chunks:
        while e > s and text[e - 1].isspace():
            e -= 1
        t = text[s:e]
        out.append({"doc_id": doc_id, "start": s, "end": e, "text": t, "tokens": n_tokens(t), "sha256": text_hash(t)})
    return out


def skip_reason(text: str) -> str | None:
    """Why a chunk is not worth an extraction call, or None. Cheap, local, no LLM."""
    words = len(text.split())
    if words < 8:
        return "too_short"
    if _is_boilerplate(text):
        return "boilerplate"
    if not _NAME.search(text):
        return "no_named_entities"
    return None


def pack(chunks: list[dict], budget: int = PACK_TOKENS) -> list[list[dict]]:
    """Group consecutive chunks into extraction calls of at most `budget` chunk tokens (an oversized chunk goes alone)."""
    packs, cur, used = [], [], 0
    for c in chunks:
        if cur and used + c["tokens"] > budget:
            packs.append(cur)
            cur, used = [], 0
        cur.append(c)
        used += c["tokens"]
    if cur:
        packs.append(cur)
    return packs
