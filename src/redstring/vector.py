"""Word-window chunks with character offsets, and local fastembed (ONNX) embeddings. No network after the model download."""
import functools
import re

import numpy as np

MODEL = "BAAI/bge-small-en-v1.5"
DIM = 384
CHUNK_WORDS, OVERLAP = 100, 20  # Phases 1-3 setting; the benchmark reproduction depends on it
_WORD = re.compile(r"\S+")  # same words as str.split() (tests/test_vector.py)


def windows(text: str) -> list[tuple[str, int, int]]:
    """Overlapping word windows as (text joined by single spaces, char_start, char_end) in `text`."""
    words = [(m.group(), m.start(), m.end()) for m in _WORD.finditer(text)]
    out = []
    for start in range(0, max(len(words) - OVERLAP, 1), CHUNK_WORDS - OVERLAP):
        w = words[start:start + CHUNK_WORDS]
        out.append((" ".join(x[0] for x in w), w[0][1] if w else 0, w[-1][2] if w else 0))
    return out


def chunk(docs: list[dict]) -> list[dict]:
    """Chunks of each doc's body; each keeps its doc's metadata."""
    return [{"doc_id": doc_id, "title": d["title"], "source": d["source"], "published_at": d["published_at"], "text": t}
            for doc_id, d in enumerate(docs) for t, _, _ in windows(d["body"])]


def embed_text(c: dict) -> str:
    """Questions name the source and title, so they are embedded with the text; missing parts are left out."""
    head = " | ".join(x for x in (c.get("source"), c.get("title")) if x)
    if c.get("heading"):  # sentences-v2 only: the section heading above a chunk; words-v1 chunks have none
        head = f"{head}\n{c['heading']}" if head else c["heading"]
    return f"{head}\n{c['text']}" if head else c["text"]


@functools.cache
def embedder():
    from fastembed import TextEmbedding  # slow import; only when embedding
    return TextEmbedding(MODEL)


EMBED_BATCH_SIZE = 32  # texts per ONNX call; 256 × 512-token chunks peaked at 9.7 GB RSS on real documents (v0.2.0)


def embed_passages(texts: list[str], batch_size: int = EMBED_BATCH_SIZE) -> np.ndarray:
    """(n, DIM) float32, L2-normalised."""
    if not texts:
        return np.zeros((0, DIM), dtype=np.float32)
    vecs = np.array(list(embedder().passage_embed(texts, batch_size=batch_size)), dtype=np.float32)
    return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


def embed_query(query: str) -> np.ndarray:
    q = next(iter(embedder().query_embed(query)))
    return (q / np.linalg.norm(q)).astype(np.float32)
