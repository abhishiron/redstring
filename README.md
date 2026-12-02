# Redstring

*Connect the clues across your documents.*

Turns a folder of documents into a knowledge graph of facts, each with its exact source text and a confidence score.

**Status: Phase 1 gate passed.** Baseline to beat: vector-2000, 67.5% (95% CI 61.5–74.0) on MultiHop-RAG dev,
below the majority baseline on comparison, temporal and null. Details: [docs/phase1_baseline.md](docs/phase1_baseline.md).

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

## Using LiteLLM locally

Optional local proxy in front of Groq (local development only; `.env` holds the keys and is never committed).
Needs LiteLLM in its own git-ignored venv (keeps its deps away from Redstring's) and `LITELLM_MASTER_KEY` in `.env`:
`py -3.13 -m venv .litellm-venv; .litellm-venv\Scripts\python -m pip install "litellm[proxy]==1.112.0"`.

```powershell
.\scripts\start_litellm.ps1    # loads .env, serves litellm.config.yaml on port 4000
curl.exe http://localhost:4000/v1/models -H "Authorization: Bearer sk-redstring-local"   # lists redstring-main
python -m redstring.evaluate --provider litellm --model redstring-main ...   # or REDSTRING_PROVIDER=litellm
python -m redstring.evaluate --provider groq ...         # back to direct Groq
python -m redstring.evaluate --provider openrouter ...   # back to OpenRouter
```

A LiteLLM run never falls back to a direct provider: if the proxy is down, the key is rejected or the alias is
missing, it stops with `Start LiteLLM: scripts/start_litellm.ps1`. Each result row records the alias, the backend
model from the response and the LiteLLM deployment id; a run aborts if the backend model changes. LiteLLM answers
are cached separately from direct-Groq answers.

`redstring-main` has one deployment per Groq key (`GROQ_API_KEY`, `GROQ_API_KEY_2..4`), routed by
`usage-based-routing-v2`. Groq rate limits are per organization: keys from the same org share one quota and add no
RPM/TPM. The current keys each have their own counters (checked via Groq's `x-ratelimit-*` headers).
