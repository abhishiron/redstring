"""Vector RAG: word-window chunks of the corpus, fastembed (local ONNX) embeddings, cosine top-k."""
import json
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding

from redstring.llm import sha256

MODEL = "BAAI/bge-small-en-v1.5"
CHUNK_WORDS, OVERLAP = 100, 20  # short chunks: ~5 fit in the 800-token context budget
INDEX_DIR = Path(".redstring/index")


def chunk(docs: list[dict]) -> list[dict]:
    """Overlapping word windows; each chunk keeps its article's metadata."""
    out = []
    for doc_id, d in enumerate(docs):
        words = d["body"].split()
        for start in range(0, max(len(words) - OVERLAP, 1), CHUNK_WORDS - OVERLAP):
            out.append({"doc_id": doc_id, "title": d["title"], "source": d["source"],
                        "published_at": d["published_at"], "text": " ".join(words[start:start + CHUNK_WORDS])})
    return out


def _embed_text(c: dict) -> str:
    return f"{c['source']} | {c['title']}\n{c['text']}"  # questions name the source, so embed it


class VectorIndex:
    def __init__(self, docs: list[dict]):
        self.chunks = chunk(docs)
        self.model = TextEmbedding(MODEL)
        texts = [_embed_text(c) for c in self.chunks]
        path = INDEX_DIR / f"{sha256(json.dumps([MODEL, texts]))}.npy"
        if path.exists():
            self.vecs = np.load(path)
        else:
            vecs = np.array(list(self.model.passage_embed(texts)), dtype=np.float32)
            self.vecs = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, self.vecs)

    def search(self, query: str, k: int = 5) -> list[dict]:
        q = next(iter(self.model.query_embed(query)))
        scores = self.vecs @ (q / np.linalg.norm(q))
        return [{**self.chunks[i], "score": float(scores[i])} for i in np.argsort(-scores)[:k]]
