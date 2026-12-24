"""v0.1 stays reproducible: with profile v0.1 (the default) the package sends byte-identical messages to the ones the
v0.1.0 code sent (hashes recorded before any Phase 5 change). Deterministic fake embeddings and LLM; no network."""
import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pytest

from redstring import llm, vector
from redstring.api import Redstring

DOCS = {
    "2026-01-15 kickoff.md": "---\nsource: meeting notes\ndate: 2026-01-15\n---\n# Kickoff\n\nWe agreed to poll every 60 "
                             "seconds. Omar owns the plan.\n\n- Use CSV import.\n- No SMS.\n",
    "nov.md": "---\ntitle: November update\nsource: operating update\ndate: 2026-11-18\n---\n# November update\n\n"
              "Current configuration:\n- Harborline polling: 30 seconds.\n- New tenant default: 60 seconds.\n\n"
              "The next decision meeting is scheduled for 2 December. No decisions have been made yet.\n",
    "draft.md": "---\nsource: planning draft, not approved\ndate: 2026-11-28\n---\n# Draft\n\n" + " ".join(
        f"Proposal {i}: trial 30-second polling as the default for new tenants." for i in range(12)) + "\n",
    "people.md": "# Owners\n\n| Person | Responsibility |\n|---|---|\n" + "".join(
        f"| Person {i} | Area {i} and acceptance |\n" for i in range(30)),
}
DECOMP = {"sub_queries": [{"query": "December 2 meeting decisions on polling", "entities": [], "sources": [],
                           "dates": [{"text": "December 2", "value": "2026-12-02", "kind": "content"}]}]}
# sha256 of json.dumps(messages, sort_keys=True) for (decompose, answer) calls, recorded with v0.1.0 code
GOLDEN = {
    "answer": ("0bbb86e9ad61725f", "913f7b12e411ea73"),
    "label": ("0bbb86e9ad61725f", "1c929a50b3c09785"),
}


def _vec(text: str) -> np.ndarray:
    seed = int.from_bytes(hashlib.sha256(text.encode()).digest()[:4], "little")
    v = np.random.default_rng(seed).standard_normal(vector.DIM).astype(np.float32)
    return v / np.linalg.norm(v)


@pytest.fixture
def calls(monkeypatch, tmp_path):
    monkeypatch.setattr(vector, "embed_passages", lambda texts, batch_size=32: np.array([_vec(t) for t in texts]))
    monkeypatch.setattr(vector, "embed_query", _vec)
    for k in ("REDSTRING_PROVIDER", "REDSTRING_MODEL", "REDSTRING_CACHE_ONLY", "REDSTRING_TRACING", "REDSTRING_CACHE",
              "GROQ_API_KEY", "OPENROUTER_API_KEY", "REDSTRING_BASE_URL", "REDSTRING_DB"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.setenv("WANDB_PROJECT", "team/test")
    out = []

    def client(provider):
        def create(model, messages, **kw):
            out.append(messages)
            text = json.dumps(DECOMP) if messages[0]["content"].startswith("You turn a question") else "Yes [1]."
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
                                   usage=SimpleNamespace(model_dump=lambda: {"prompt_tokens": 1, "completion_tokens": 1}),
                                   model=model)
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    monkeypatch.setattr(llm, "_client", client)
    for name, text in DOCS.items():
        (tmp_path / name).write_bytes(text.encode())
    return out


def _hashes(msgs) -> tuple[str, str]:
    return tuple(hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()[:16] for m in msgs)


@pytest.mark.parametrize("style", ["answer", "label"])
def test_v01_messages_unchanged(calls, tmp_path, style):
    rs = Redstring(tmp_path)
    rs.index()
    rs.ask("What did the December 2 meeting decide about polling?", style=style, profile="v0.1")
    assert _hashes(calls) == GOLDEN[style], _hashes(calls)
