"""Benchmark loaders (pinned upstream commits) and the frozen MultiHop-RAG dev/test split."""
import json
import random
import sys
import urllib.request
from pathlib import Path

from redstring.llm import sha256

RAW_DIR = Path("data/raw")
SPLIT_PATH = Path("data/splits/multihop_rag.json")
DEV_FRACTION = 0.3

_MHR = "https://huggingface.co/datasets/yixuantt/MultiHopRAG/resolve/71ac0d0bd1f951d2d6b70311f7d2ae404e1ffa82"
_RDR = "https://raw.githubusercontent.com/tonytan48/Re-DocRED/ccfb54f5ddf5836027c87badda10f6dfc56efaac/data"
URLS = {
    "multihop_rag_questions.json": f"{_MHR}/MultiHopRAG.json",
    "multihop_rag_corpus.json": f"{_MHR}/corpus.json",
    **{f"redocred_{s}.json": f"{_RDR}/{s}_revised.json" for s in ("train", "dev", "test")},
}


def _fetch(name: str) -> Path:
    path = RAW_DIR / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(URLS[name], tmp)
        tmp.replace(path)
    return path


def _load(name: str):
    return json.loads(_fetch(name).read_text(encoding="utf-8"))


def load_multihop_questions() -> list[dict]:
    """2,556 dicts: query, answer, question_type, evidence_list."""
    return _load("multihop_rag_questions.json")


def load_multihop_corpus() -> list[dict]:
    """609 news articles: title, author, source, published_at, category, url, body."""
    return _load("multihop_rag_corpus.json")


def load_redocred(split: str = "test") -> list[dict]:
    """Re-DocRED docs: title, sents (tokenised), vertexSet (entity mentions), labels (h, t, r, evidence)."""
    return _load(f"redocred_{split}.json")


def make_split(questions: list[dict], dev_fraction: float = DEV_FRACTION, seed: int = 0) -> dict:
    """Stratified by question_type; returns question indices into MultiHopRAG.json."""
    by_type: dict[str, list[int]] = {}
    for i, q in enumerate(questions):
        by_type.setdefault(q["question_type"], []).append(i)
    rng = random.Random(seed)
    dev, test = [], []
    for qtype in sorted(by_type):
        idx = by_type[qtype]
        rng.shuffle(idx)
        n_dev = round(len(idx) * dev_fraction)
        dev += idx[:n_dev]
        test += idx[n_dev:]
    return {"seed": seed, "dev_fraction": dev_fraction, "dev": sorted(dev), "test": sorted(test)}


def load_split() -> dict:
    """The frozen split, after checking the questions file is the one it was made from."""
    split = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))
    if sha256(_fetch("multihop_rag_questions.json").read_text(encoding="utf-8")) != split["source_sha256"]:
        raise RuntimeError("MultiHopRAG.json changed since the split was frozen")
    return split


if __name__ == "__main__" and sys.argv[1:] == ["split"]:
    if SPLIT_PATH.exists():
        sys.exit(f"{SPLIT_PATH} already exists: the split is frozen and must never be regenerated.")
    split = make_split(load_multihop_questions())
    split["source_sha256"] = sha256(_fetch("multihop_rag_questions.json").read_text(encoding="utf-8"))
    SPLIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    SPLIT_PATH.write_text(json.dumps(split), encoding="utf-8")
    print(f"wrote {SPLIT_PATH}: {len(split['dev'])} dev / {len(split['test'])} test")
