# Redstring

*Connect the clues across your documents.*

Turns a folder of documents into a knowledge graph of facts, each with its exact source text and a confidence score.

**Status: Phase 2 done.** Claim extraction with gpt-oss-120b on W&B Inference:
- Re-DocRED (50 test documents, end to end, no gold entities): micro F1 0.238 (range 0.236–0.242 over 3 runs),
  evidence-backed F1 0.283.
- All 609 MultiHop-RAG articles: 3,553 claims after strict news grounding (5.8 per article) for $1.92; precision
  73% correct (95% CI 57–85%) and 97% correct or borderline on the graded sample.
- Coverage: the claims cover only 13.8% of the gold evidence facts of the Phase 1 dev questions, so retrieval
  cannot rely on claims alone.

Details: [docs/phase2_results.md](docs/phase2_results.md). Phase 1 baseline to beat: vector-2000 at temperature 0,
68.5% (95% CI 62.0–75.0) on MultiHop-RAG dev ([docs/phase1_baseline.md](docs/phase1_baseline.md)).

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

`redstring-main` has one deployment: `GROQ_API_KEY` (one account; daily limits are waited out, resuming from cache).
