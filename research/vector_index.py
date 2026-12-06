"""Phases 1-3 in-memory vector index over the MultiHop-RAG corpus; embeddings cached as .npy under .redstring/index."""
import json
from pathlib import Path

import numpy as np

from redstring import vector
from redstring.llm import sha256

INDEX_DIR = Path(".redstring/index")


class VectorIndex:
    def __init__(self, docs: list[dict]):
        self.chunks = vector.chunk(docs)
        self.model = vector.embedder()
        texts = [vector.embed_text(c) for c in self.chunks]
        path = INDEX_DIR / f"{sha256(json.dumps([vector.MODEL, texts]))}.npy"
        if path.exists():
            self.vecs = np.load(path)
        else:
            self.vecs = vector.embed_passages(texts)
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, self.vecs)

    def search(self, query: str, k: int = 5) -> list[dict]:
        scores = self.vecs @ vector.embed_query(query)
        return [{**self.chunks[i], "score": float(scores[i])} for i in np.argsort(-scores)[:k]]
