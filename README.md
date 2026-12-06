# Redstring

*Connect the clues across your documents.*

Turns a folder of documents into a knowledge graph of facts, each with its exact source text and a confidence score.

**Status: Phase 3 done**, retrieval, [docs/phase3_retrieval.md](docs/phase3_retrieval.md), all on the frozen 200 Phase 1 dev
questions (150 answerable, 50 null); tuning only on the other 527 answerable dev questions:
- **Selected system: LLM question decomposition + source/date-filtered vector search: 84.0%** (95% CI 78–89) vs
  68.5% vector-2000 (p < 0.001) and 72.5% for the claim-entity hybrid (p < 0.001). Comparison 74% (from 48%),
  temporal 74% (from 40%), false refusals 6% (from 30%). One extra gpt-oss-120b call, $0.0002 per question.
- **The claim-graph entity index adds no answer value on MultiHop-RAG**: entities vs source/date only, 72.5% vs
  73.5% without decomposition and 80.5% vs 84.0% with it. The benchmark's questions span several named articles,
  they do not chain relations, so outlet + date + one search per article is what they need.
- Decomposer prompt v2 stops the model writing guessed answers into retrieval (flagged sub-queries 37 → 1 on the
  200); v1's 86.5% is within noise (p = 0.30) and superseded.

**Phase 2 done**, claim extraction with gpt-oss-120b on W&B Inference:
- Re-DocRED (50 test documents, end to end, no gold entities): micro F1 0.238 (range 0.236–0.242 over 3 runs),
  evidence-backed F1 0.283.
- All 609 MultiHop-RAG articles: 4,081 claims (6.7 per article) for $1.92; precision 72.5% correct (95% CI
  57–84%) and 97.5% correct or borderline on 40 graded claims.
- Coverage: the claims cover only 14.5% of the gold evidence facts of the Phase 1 dev questions, so retrieval
  cannot rely on claims alone.

Details: [docs/phase2_results.md](docs/phase2_results.md). Phase 1 baseline to beat: vector-2000 at temperature 0,
68.5% (95% CI 62.0–75.0) on MultiHop-RAG dev ([docs/phase1_baseline.md](docs/phase1_baseline.md)).

## Layout

```
src/redstring/   the published package (user-facing code only)
  llm.py         every LLM call: task routing, retry, failover, disk cache, Langfuse tracing
  retrieval.py   Phase 3 selected retrieval: source/date parsing, meta ranking, budget split per sub-query
  decompose.py   LLM question decomposition (prompts decompose-v1/v2)
  answer.py      answer prompts, context packing, short-label parsing
research/        benchmark code, not published; imports the package (python -m research.evaluate ...)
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
python -m research.evaluate --provider litellm --model redstring-main ...   # or REDSTRING_PROVIDER=litellm
python -m research.evaluate --provider groq ...         # back to direct Groq
python -m research.evaluate --provider openrouter ...   # back to OpenRouter
```

A LiteLLM run never falls back to a direct provider: if the proxy is down, the key is rejected or the alias is
missing, it stops with `Start LiteLLM: scripts/start_litellm.ps1`. Each result row records the alias, the backend
model from the response and the LiteLLM deployment id; a run aborts if the backend model changes. LiteLLM answers
are cached separately from direct-Groq answers.

`redstring-main` has one deployment: `GROQ_API_KEY` (one account; daily limits are waited out, resuming from cache).
