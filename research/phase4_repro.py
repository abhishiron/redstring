"""Phase 4: reproduce the frozen-200 Phase 3 result (decomp v2 + meta, 84.0%) through the public Redstring API."""
from pathlib import Path

import yaml


def export_markdown(corpus: list[dict], folder: Path) -> list[Path]:
    """One NNNN.md per article in corpus order: YAML front matter (title, source, date = the original published_at
    string), then the body verbatim. Bytes are written as is, so no newline translation on Windows."""
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for i, d in enumerate(corpus):
        front = yaml.safe_dump({"title": d["title"], "source": d["source"], "date": d["published_at"]},
                               allow_unicode=True, sort_keys=False, width=10**9)
        path = folder / f"{i:04d}.md"
        path.write_bytes(f"---\n{front}---\n{d['body']}".encode("utf-8"))
        out.append(path)
    return out
