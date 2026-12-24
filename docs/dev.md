# Development setup

This page covers working on Redstring from a clone: loading keys, the repository layout, tests and CI, datasets,
cache-only runs and the optional LiteLLM proxy. Back to the [README](../README.md).

## Loading keys from `.env`

From a clone of this repository you can copy the template and load it into your shell instead of exporting a key by
hand. Redstring itself does not read `.env`; `.env` is git-ignored, and `.env.example` holds no keys:

```bash
cp .env.example .env                     # fill in one key
set -a; source .env; set +a              # bash / zsh
# PowerShell: . .\scripts\load_env.ps1
```

## Dev setup

```bash
pip install -e ".[dev,pdf,docx]"   # editable install also puts research/ on the path
cp .env.example .env               # keys for the research runs; never committed
pytest -q
```

CI (GitHub Actions) runs `deptry` and the test suite, then builds the wheel, installs it into a clean environment and
indexes the example folder. `ask` and `extract` are not run in CI (no API keys).

## Datasets and cache-only runs

Datasets download on first use into `data/raw/` (git-ignored). MultiHop-RAG questions are split by type, seed 0:
767 dev / 1,789 test; tuning only on dev, the test split is touched once for final numbers
(`tests/test_data.py` pins the split file's hash). Research runs pin `--provider` and cache every reply in
`.redstring/cache`; `REDSTRING_CACHE_ONLY=1` turns a cache miss into an error instead of an API call.

## Layout

```
src/redstring/   the published package (user-facing code only)
  api.py, cli.py Redstring class and the redstring command
  ingest.py      files, metadata, chunks with positions          store.py   the SQLite index
  loaders.py     PDF / DOCX text extraction and cleaning         vector.py  chunk windows, local embeddings
  ask.py         ask pipeline and citations                      retrieval.py  source/date parsing, ranking
  decompose.py   question decomposition                          answer.py  answer prompts, context packing
  profiles.py    answer settings (v0.5 default, v0.1, v0.2)       verify.py  word-level citation check (v0.2)
  llm.py         every LLM call: providers, cache, optional tracing
  extract.py ... claim extraction (Phase 2); extract_folder.py runs it over an index (not used by ask)
research/        benchmark code, not published; imports the package (python -m research.evaluate ...)
data/splits/     frozen dev/test split, committed, never edited
tests/           pytest, no network
docs/            design notes, results, architecture, case study, demo script
```

## LiteLLM (research runs only)

Optional local proxy in front of Groq, in its own git-ignored venv:
`py -3.13 -m venv .litellm-venv; .litellm-venv\Scripts\python -m pip install "litellm[proxy]==1.112.0"`, then
`.\scripts\start_litellm.ps1` and `python -m research.evaluate --provider litellm --model redstring-main ...`.
A LiteLLM run never falls back to a direct provider; its answers are cached separately.
