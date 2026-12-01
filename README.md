# Redstring

*Connect the clues across your documents.*

Turns a folder of documents into a knowledge graph of facts, each with its exact source text and a confidence score.

**Status: Phase 0 (foundations).** Nothing user-facing yet.

## Layout

```
src/redstring/   engine (all logic lives here)
  llm.py         every LLM call: task routing, retry, failover, disk cache, Langfuse tracing
  data.py        MultiHop-RAG + Re-DocRED loaders (pinned commits), frozen dev/test split
data/splits/     frozen split — committed, never edited
tests/           pytest, no network
demo/            (Phase 7) Streamlit app, thin layer over the engine
```

## Dev setup

```bash
pip install -e ".[dev]"
cp .env.example .env     # add GROQ_API_KEY (+ LANGFUSE_* for tracing), then export it
pytest -q
python -m redstring.llm  # Phase 0 gate: one live traced call, then the same call from cache
```

Datasets download on first use into `data/raw/` (git-ignored).

## Split

MultiHop-RAG questions, stratified by type, seed 0: 767 dev / 1,789 test.
Tune only on dev. Test is touched once, for final numbers. `tests/test_data.py` pins the split file's hash.
