# Phase 4 design: Redstring v0.1 as an installable package

Status: **approved 2026-12-06** with the decisions in section 12; being built in the order of section 10. Rules carried over: W&B Inference
`openai/gpt-oss-120b`, temperature 0, everything cached, for any evaluation; the test split is never touched.

Goal: `pip install redstring-kg`, point it at a folder of your own `.md` / `.txt` files, ask questions, get answers
with citations down to file and line. Built around the Phase 3 selected system (LLM decomposition `decompose-v2` +
source/date-filtered vector search, 84.0% on the frozen 200). The claim graph is an optional extra step: Phase 3
found it adds no answer value on MultiHop-RAG (section 17), so `ask` does not need it.

## 1. Package and CLI

- PyPI name `redstring-kg` (already in `pyproject.toml`), import name `redstring`, console script `redstring`
  (`[project.scripts] redstring = "redstring.cli:main"`). Version `0.1.0`. Python ≥ 3.11.
- CLI with `argparse` (stdlib, no new dependency).

| command | what it does | network | cost |
|---|---|---|---|
| `redstring index <folder>` | read files, parse metadata, chunk, embed locally with fastembed, write the SQLite store. Incremental: unchanged files (same SHA-256) are skipped, changed files re-chunked, deleted files removed. | first run only: downloads the embedding model (tens of MB, Hugging Face; size to be measured) | free |
| `redstring extract` | optional claim extraction (Phase 2 `extract-v4`, single pass) over indexed documents not yet extracted. Prints an estimate first and asks `Proceed? [y/N]`; `--yes` skips the prompt, `--estimate` only prints it. | LLM endpoint | tokens |
| `redstring ask "<question>"` | decomposition → filtered search per sub-query → answer with citations. `--style answer` (default) or `--style label`; `--json` for machine output; `--show-context` prints the chunks sent. | LLM endpoint | 2 calls |
| `redstring inspect` | stats (documents, chunks, words, metadata coverage, date range, sources, entities, claims, cache hits). Subcommands: `inspect docs`, `inspect chunks <file>`, `inspect entities [--top N]`, `inspect claims [<file>]`. | none | free |

Common flags: `--db PATH` (default below), `--provider`, `--model`. **No `--api-key` flag** (it would end up in
shell history); keys come only from the environment.

Store location: `<folder>/.redstring/redstring.db` for `index <folder>`; other commands find it by walking up from
the current directory, or take `--db` / `REDSTRING_DB`. The `.redstring/` folder is skipped when indexing, and
`index` writes `.redstring/.gitignore` containing `*` so the store and cache never get committed. The README warns
that in a cloud-synced folder (Dropbox, OneDrive, iCloud) `.redstring/`, with its cache of model replies, syncs too.

### Python API

```python
from redstring import Redstring

rs = Redstring("./my_docs")              # opens or creates ./my_docs/.redstring/redstring.db
rs.index()                               # -> IndexReport(added, updated, removed, skipped, chunks)
a = rs.ask("Did X change its policy after the March memo?")
a.text                                   # "Yes. The March memo ... [1] ... [2]"
a.citations                              # [Citation(n=1, path="memos/2024-03.md", line_start=12, line_end=19,
                                         #           char_start=..., char_end=..., title=..., source=..., date=..., text=...)]
a.sub_queries, a.usage, a.cost_usd, a.cached
rs.ask(q, style="label")                 # short-label benchmark mode, a.text == "Yes" / a name / "Insufficient information."
rs.extract(estimate_only=True)           # -> Estimate(documents, packs, prompt_tokens, completion_tokens, cost_usd | None)
rs.extract()                             # runs it (the API does not prompt; the CLI does)
rs.stats(); rs.documents(); rs.chunks("memos/2024-03.md"); rs.claims()
```

`Redstring(folder, db=None, provider=None, model=None)`. Everything the CLI does goes through this class; the CLI is
argument parsing and printing only.

## 2. Storage: one SQLite file

Stdlib `sqlite3`, WAL mode. Tables:

| table | columns |
|---|---|
| `meta` | `key, value`: schema version, embedding model name and dimension, chunker settings, redstring version |
| `documents` | `id, path` (relative to the folder, `/` separators, unique), `sha256, n_chars, title, source, date` (ISO `YYYY-MM-DD` or full ISO time, or NULL), `metadata_from` (`sidecar` / `front_matter` / `filename` / `none`, per field as JSON), `body_offset` (chars of front matter before the body), `body_line` (line where the body starts), `indexed_at, extracted_at` |
| `chunks` | `id, doc_id, ord, text, char_start, char_end, line_start, line_end, embedding BLOB` |
| `entities` | `id, name, norm, type` (from claims; empty until `extract` runs) |
| `claims` | `id, doc_id, subject_id, relation, object_id, object_text, status, evidence, evidence_start, evidence_end, grounding_distance, properties JSON, prompt_version, model` |

`ON DELETE CASCADE` from documents, so a deleted or changed file takes its chunks and claims with it.

**Embeddings:** `BAAI/bge-small-en-v1.5` (384 dims), L2-normalised, stored as raw `float32` bytes (1,536 bytes per
chunk). On open, all rows load once into one `(n, 384)` numpy array (`np.frombuffer` over the concatenated blobs);
search is `vecs @ q` and `argsort`, exactly the Phase 1–3 `VectorIndex.search`. No vector extension, nothing native
beyond numpy and fastembed's ONNX runtime.

**Size limit of this approach** (estimates, to be measured on the MultiHop corpus during the build):

| chunks | ≈ words of text | vector RAM | brute-force search |
|---|---|---|---|
| 13,441 (MultiHop-RAG, 609 articles) | 1.1 M | 21 MB | ~5 ms |
| 100,000 | 8 M | 154 MB | ~30 ms |
| 500,000 | 40 M | 770 MB | ~150 ms + slow open |

Practical v0.1 limit: **~200,000 chunks** (≈ 16 M words, a few thousand books or tens of thousands of notes). Beyond
that the load time and RAM grow linearly and a real ANN index is needed (v0.2 question). Embedding speed on CPU, not
search, is the first wall: indexing 100k chunks is minutes, not seconds; `index` shows a progress line.

**Measured** (MultiHop-RAG, 609 articles, 13,441 chunks, this laptop's CPU, `results/phase4_repro.json`): index
1,177 s (≈ 11 chunks/s, while another evaluation job shared the CPU), SQLite file 54 MB of which 21 MB vectors,
brute-force search 6.3 ms per query. At that embedding rate 100k chunks take about 2.5 hours on a laptop CPU, so
embedding speed, not search, is the practical limit; the README says so.

## 3. Metadata on users' files

Three fields matter to the pipeline: **title**, **source**, **date** (publish/written date). Each field is taken from
the first of these that has it:

1. **`metadata.jsonl` sidecar** in the folder root, one object per line: `{"path": "memos/2024-03.md", "title": ...,
   "source": ..., "date": ...}`. For files the user cannot or will not edit (e.g. exported `.txt`).
2. **YAML front matter** at the very top of a `.md` (or `.txt`) file between `---` lines: `title`, `source`, `date`
   (aliases accepted: `published`, `published_at`, `created` for date; `author`/`publisher` are not mapped to source
   in v0.1). Parsed with `yaml.safe_load`; a date YAML turns into a `date`/`datetime` object is written back as ISO.
   The front matter is stripped from the indexed body; line numbers still count it, so citations point at real lines.
3. **Filename / content**: date from a `YYYY-MM-DD` (or `YYYY_MM_DD`, `YYYYMMDD`) in the file name; title from the
   first `# Heading` of a markdown file, else the file name stem.
4. Otherwise NULL.

**File modification time is never used as a date.** It changes on copy, checkout and sync, and a wrong date steers
the date filter to the wrong documents, which is worse than no date. A field with no value stays NULL, and
`inspect` reports coverage ("date: 41 of 230 documents, from front matter 30, filename 11").

Reading: `.md`, `.markdown`, `.txt`, UTF-8 (BOM stripped). A file that is not valid UTF-8 is skipped and listed in the
report, not guessed at. Hidden files and folders are skipped.

## 4. Ask pipeline

```
question ─► decompose (1 LLM call, JSON, cached) ─► 1–3 sub-queries {query, entities, sources, dates}
        ─► per sub-query: vector ranking, chunks matching its sources + publish-date windows first, then the rest;
           packed into budget / n tokens, no chunk twice
        ─► fill the leftover budget with vector results for the whole question
        ─► answer (1 LLM call, cached) ─► text + citations
```

This is `decompose.merged_ranking` with the meta base, unchanged. To make it run on the SQLite store, the meta ranking
(`Retriever.ranked(...)["meta"]`) is moved into one function over `(chunks, vecs, publish dates, source aliases)` that
both the benchmark `Retriever` and the package call, so the benchmark and the package run the same code.

**Chunking** stays the Phase 1–3 word window (100 words, 20 overlap) with the embedded text
`"{source} | {title}\n{text}"`. New: each word keeps its character offset (a `\S+` scan that yields the same words as
`str.split()`, checked by a test), so a chunk knows `char_start/char_end` and from them `line_start/line_end` in the
original file. When source or title is missing, the missing part and its separator are left out of the embedded text.

**Graceful fallback when metadata is missing:** the filter is already soft (matching chunks first, then the rest),
so:
- a sub-query names a source no document has, or the corpus has no sources: no source filter for it;
- a sub-query has dates but documents have none, or the date is unparseable: no date filter for it; documents
  without a date never match a date window but are still ranked after the matches;
- the decomposition reply is not valid JSON or has no usable sub-query: plain vector search on the question;
- the LLM call fails after retries: the error is shown; no answer is invented.

**Decomposition prompts.** `decompose-v2` is frozen and names news outlets and "published September to December
2023", so it is used only in benchmark reproduction. User corpora get `decompose-docs-v1`: same rules and the same
no-guessed-answers line, with "documents" for "news articles", "sources" for "news outlets", the corpus's own source
names (up to 50, else none listed) and its own date range ("a date without a year is in {latest year}"); the date
sentence is dropped when no document has a date. Check before release, retrieval only and on the 527 tuning questions
(not the 200): fact recall of `decompose-docs-v1` vs `decompose-v2` (≈ 527 decomposition calls, ~$0.10).
**Pass rule:** the 95% paired-bootstrap CI of the per-question fact-recall difference (docs-v1 − v2) has a lower bound
above −3 points. If not, tune on the tuning set only and retest once.

**Two answer styles:**

| | `answer` (default, users) | `label` (benchmark) |
|---|---|---|
| answer prompt | new `answer-cited-v1`: answer in plain prose using only the context; put `[n]` after each claim; if the context does not contain the answer, say so | `baseline-v2` vector prompt (Phases 1–3), short label or `Insufficient information.` |
| context header per chunk | `[n] {path} lines {a}-{b} \| {source} \| {date} \| {title}` (missing fields left out) | `[n] Source: … \| Published: … \| Title: …` exactly as Phases 1–3 |
| budget | 2,000 tokens (`--budget` to change) | 2,000 tokens |
| citations | every `[n]` in the reply mapped to its chunk: path, line range, char range; numbers not in the context are dropped and reported as `invalid_citations` | the chunks in context are returned as citations, no markers |

Both use temperature 0 and `reasoning_effort="low"`. Label mode reproduces the Phase 3 calls exactly: checked in
`results/dev_wandb_decomp2-2000_t0_n200.json` meta and `evaluate.answer` / `decompose.decompose`: answer prompt
version `baseline-v2-vector`, decomposition `decompose-v2`, both on W&B `openai/gpt-oss-120b`, `temperature=0`,
`reasoning_effort="low"`, no other parameters; ranked list cut to k = 60 before packing to 2,000 tokens.

The free-form style ships without an accuracy number. On the 527 tuning questions (not the 200) v0.1 reports: the
share of answers with at least one valid citation, the invalid-citation rate (citation numbers not in the context /
all citation numbers), and how often the cited chunks include a gold evidence document.

## 5. Providers

Any OpenAI-compatible chat endpoint. Resolution order: CLI flag / constructor argument → environment.

| variable | meaning |
|---|---|
| `REDSTRING_PROVIDER` | `wandb`, `groq`, `openrouter` or `custom` |
| `REDSTRING_BASE_URL`, `REDSTRING_API_KEY` | for `custom` (any OpenAI-compatible URL, e.g. a local vLLM or LiteLLM) |
| `REDSTRING_MODEL` | overrides the preset model |
| `WANDB_API_KEY` + `WANDB_PROJECT`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` | the presets' keys |

Presets (base URL, key variable, default model `openai/gpt-oss-120b` on all three): W&B Inference, Groq, OpenRouter,
reusing `llm.PROVIDERS`. If no provider is set, the first preset whose key is present is used, and `ask` prints which.
The package pins one provider and model per call: **no silent failover** to another provider (a user should not be
billed by, or send documents to, a provider they did not pick). The benchmark `ROUTES` stay as they are for the
research scripts.

**Keys are never written anywhere.** They are read from the environment at call time and passed to the client. The
cache stores reply text, model, provider name, usage and latency only (as now); the store holds no config with keys;
nothing logs request headers; exceptions are re-raised with the provider name and status, not the request. A test
greps the cache files and the database after a fake-key run for the key string.

Cost: the known list prices (`evaluate.PRICE`, W&B) give a `cost_usd`; for other providers/models the price is unknown
and only tokens are shown.

## 6. Privacy

- **No telemetry**, no analytics, no update checks.
- **Langfuse is an optional extra**: `pip install redstring-kg[tracing]`, and tracing is on only when
  `REDSTRING_TRACING=1` and the `LANGFUSE_*` keys are set. Today `llm.py` imports `langfuse.openai` unconditionally;
  it changes to the plain `openai` client by default (and drops the Langfuse-only `name=`/`metadata=` arguments then).
  `langfuse` moves out of the core dependencies.
- Network traffic: the embedding model download on first `index`, and the chosen LLM endpoint for `ask`/`extract`.
  `index` and `inspect` never call an LLM. What is sent: the question, and for `ask` the retrieved chunks; for
  `extract` the document text. The README says this plainly.
- The cache (`<folder>/.redstring/cache/`, or `REDSTRING_CACHE`) holds model replies, which contain document content;
  it stays local, and deleting `.redstring/` removes every trace.

## 7. Reproduction check: frozen-200 at 84.0% through the public API

The point: the public `Redstring` path, not the research scripts, gives the selected system's answers.

1. `scripts/phase4_export_multihop.py` writes the 609 MultiHop-RAG corpus articles (corpus only; no questions) to a
   git-ignored folder `data/multihop_md/`, one `NNNN.md` per article in corpus order, YAML front matter `title`,
   `source`, `date` (the original `published_at` string), body verbatim.
2. `Redstring("data/multihop_md").index()`. Check: 13,441 chunks, and every chunk's text equals the Phase 1–3 chunk
   text at the same position.
3. For the 200 frozen dev ids (`sample_dev(questions, 50)`, seed 0, dev only), call
   `rs.ask(q, style="label", provider="wandb", decompose_prompt="decompose-v2")` in **cache-only mode**
   (`REDSTRING_CACHE_ONLY=1`: a cache miss raises instead of calling the API, so the check cannot spend money or
   quietly produce new answers).
4. Pass = all three of:
   - 200/200 decomposition and 200/200 answer calls are cache hits (the cache key is the hash of the exact messages,
     so a hit proves byte-identical prompts and context);
   - the context articles per question equal `context_docs` in `results/dev_wandb_decomp2-2000_t0_n200.json`;
   - all 200 labels equal that file's, giving 168/200 = **84.0%**.
   Written to `results/phase4_repro.json`.
5. A CI test (no network, no data) guards it afterwards: on a small fixture corpus, the messages the package sends in
   label mode equal the messages `evaluate.answer` + `DecompRetriever` build, byte for byte.

Known risk: if fastembed produces slightly different vectors than the stored Phase 1–3 index (another fastembed or
onnxruntime version), a few rankings may change and those questions miss the cache. The script then reports the misses
by id instead of passing; fix = pin the fastembed version used for the Phase 3 runs.

## 8. Extraction (optional)

- Reuses `extract.py` single pass, `extract-v4`, Phase 2 sentence chunker and packs, `loose` grounding,
  `mark_reported`. Two-pass stays off (Phase 2: one in five sampled two-pass news claims wrong).
- Schema: the shipped `news.yaml` by default; `--schema my.yaml` for a custom one.
- **Estimate before spending:** packs are built locally (tiktoken, free), prompt tokens = packs × (system prompt +
  pack tokens), completion tokens ≈ 0.95 × prompt (Phase 2 corpus: 2,529,691 / 2,676,902), cost from the list price
  when known. Phase 2 reference shown alongside: 609 news articles cost $1.92 on W&B.
- Only documents with `extracted_at` NULL or changed since are sent; replies are cached, so an interrupted run resumes.

## 9. Release

1. Build `sdist` + wheel (`python -m build`); check the wheel includes `schemas/*.yaml` and the console script.
2. Upload to **TestPyPI** (`twine upload --repository testpypi`; token from the environment, no `.pypirc` written).
3. **Install test in a clean environment:** new venv, `pip install -i https://test.pypi.org/simple/
   --extra-index-url https://pypi.org/simple/ redstring-kg==0.1.0`, then in an empty temp dir: `redstring --help`,
   `redstring index examples/notes`, `redstring inspect`, one `redstring ask` with a W&B key (cents), one with
   metadata missing. Same in CI on each push: build the wheel, install it into a fresh venv, run index + inspect on a
   fixture folder (fastembed model cached in Actions); `ask` stays out of CI (needs a key).
4. **Real PyPI only after your OK.**

**TestPyPI install test (2026-12-06).** 0.1.0 uploaded to TestPyPI; its files are byte-identical to the local build
of commit `97c1f41` (wheel sha256 `11623ffe…950d`, sdist `c201536b…c32e`). Installed with
`pip install -i https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ redstring-kg==0.1.0` into a
new venv and run from an empty folder (Windows 11, Python 3.13):

| check | result |
|---|---|
| package loads from the venv; `research` and `langfuse` not installed | yes |
| `redstring --help`, `--version` | 0.1.0 |
| `redstring index` on a copy of `examples/notes` | 4 documents, 4 chunks; title 4/4, source 2/4, date 3/4 (front matter, heading, sidecar, file name) |
| `redstring ask` with metadata (W&B gpt-oss-120b) | right answer, cites `meetings/vendor-call.md:6-15` and `2024-04-02 budget review.md:1-6` |
| `redstring index` + `ask` on a folder with one `.txt` and no metadata | source 0/1, date 0/1, title from the file name; right answer, cites `notes.txt:1-1` |
| API key in any file under either `.redstring/` | none |

`redstring-kg` on real PyPI: `https://pypi.org/pypi/redstring-kg/json` returns 404 (name free, checked 2026-12-06).

Changed after the TestPyPI upload, before PyPI: the LICENSE copyright holder (now Abhishek Kumar) and a test that
the displayed answer text shows `[n]`, not gpt-oss's `【n】` (the code already did this). The PyPI 0.1.0 files are
therefore rebuilt from the tagged commit `v0.1.0` and differ from the TestPyPI 0.1.0 files in the LICENSE text only.

**PyPI (2026-12-06).** 0.1.0 is on PyPI; its wheel and sdist are byte-identical to the `v0.1.0` build (wheel sha256
`94617529…23ad55`, sdist `d2e29857…659c`). `pip install redstring-kg` into a new venv gives 0.1.0 without `research` or
Langfuse; `index` + `inspect` on `examples/notes` give the same coverage as above, and `ask` answers with citations on
the example notes (with metadata) and on a single `.txt` without metadata. The API key is in no stored file. Release
notes: `docs/releases/v0.1.0.md`.

README quickstart (replaces the current top section; research notes move below):

```bash
pip install redstring-kg
export WANDB_API_KEY=... WANDB_PROJECT=team/project   # or GROQ_API_KEY / OPENROUTER_API_KEY / REDSTRING_BASE_URL+KEY
redstring index ./my_notes
redstring ask "What did we decide about the vendor contract, and when?"
```

plus the front matter / `metadata.jsonl` example, what is sent where (section 6), and the result on MultiHop-RAG with
its caveats.

**v0.1 limits** (in the README): `.md` and `.txt` only, **no PDF until v0.2**, no DOCX/HTML; English embedding model;
brute-force search, ~200k chunks; one local user per store (no server, no concurrent writers); free-form answers not
benchmarked; dates are only as good as the metadata given; claim graph not used by `ask`.

## 10. Build order (after approval)

1. Shared meta ranking function + offsets-aware chunker, with tests that they match Phase 3 output.
2. SQLite store, ingest and metadata, `index` + `inspect`.
3. Provider presets, Langfuse made optional, cache-only mode; key-leak test.
4. `ask` both styles, citations; byte-identity CI test.
5. Reproduction check (section 7); then `decompose-docs-v1` retrieval check on the tuning set.
6. `extract` with estimate.
7. Packaging, CI wheel install test, README, TestPyPI, clean-env install test. Stop for your OK before PyPI.

Step 1 also moves the benchmark-only code (`data.py`, `evaluate.py`, `entity_retrieval.py`, `recall.py`,
`redocred.py` and the decomposition tuning commands) to an unpublished `research/` folder that imports the package.
The wheel ships only user-facing code; what the package and the research code share (answer prompts, context
packing, label parsing, meta ranking, source parsing) lives in the package. `rapidfuzz` and `httpx` move to a
`research` extra; deptry checks `src/` against the core dependencies only. Commit after each step with tests passing;
push after steps 2, 4 and 7 and check CI.

Name check (2026-12-06): `redstring-kg` is free on PyPI and TestPyPI. A different project named `redstring` exists on
PyPI; it would clash with our import name `redstring` only if both were installed in one environment (noted in the
README limits).

## 11. Results (step 5)

**Reproduction: passed** (`python -m research.phase4_repro`, `results/phase4_repro.json`). The 609 articles were
exported as markdown with front matter and indexed through `Redstring`; the frozen 200 dev questions were asked with
`rs.ask(q, style="label", provider="wandb", decompose_prompt="v2")` in cache-only mode, no API key set:

| check | result |
|---|---|
| chunks | 13,441, every chunk text equal to Phases 1–3 |
| embeddings vs the Phase 3 index | max abs difference 0.0 |
| decomposition + answer calls served from the Phase 3 cache | 200 / 200 questions (0 misses) |
| context articles equal to `results/dev_wandb_decomp2-2000_t0_n200.json` | 200 / 200 |
| labels equal | 200 / 200 |
| accuracy | **168 / 200 = 84.0%** |

Metadata: 2 of 609 titles differ from the corpus by a trailing no-break space, which the package strips (documents
111 and 202). Neither is in any of the 200 contexts and the embeddings are unaffected; the strip is kept because it
is right for users' files.

**`decompose-docs-v1` vs `decompose-v2`, 527 tuning questions** (`python -m research.phase4_tuning --decomp`,
`results/phase4_decomp_docs_v1.json`; meta base, 2,000 tokens, retrieval only):

| prompt | fact recall | doc recall | all gold docs | Hits@ctx | parse failures |
|---|---|---|---|---|---|
| v2 | 50.1% | 80.5% | 56.7% | 81.4% | 0 |
| docs-v1 | 50.1% | 80.9% | 59.2% | 83.1% | 0 |

Paired difference in fact recall (docs-v1 − v2): +0.06 points, 95% paired-bootstrap CI −1.28 to +1.41 (higher on 46
questions, lower on 42). Lower bound above −3 points: **passed**, no tuning needed. By type, fact recall docs-v1 /
v2: comparison 63.2 / 64.3, inference 33.6 / 33.2, temporal 54.3 / 52.9. Cost: 1,054 decomposition calls, $0.24.
Caveat: on this corpus docs-v1 lists all 49 outlet names, which v2 never had; a folder with more than 50 sources gets
no list.

**Free-form answers (`answer-cited-v1`), 527 tuning questions** (`python -m research.phase4_tuning --answers`,
`results/phase4_answer_citations.json`; through `Redstring.ask`, decompose-docs-v1, W&B gpt-oss-120b, temperature 0).
No accuracy number (decision 3), only citation checks:

| | all | comparison | inference | temporal |
|---|---|---|---|---|
| answers with ≥ 1 valid citation | 98.7% | 99.5% | 98.0% | 98.4% |
| cited chunks include a gold evidence document | 95.5% | 98.6% | 90.8% | 97.6% |

Invalid-citation rate (numbers not in the context / all citation numbers): 0.0%. Cited chunks
cover every gold document in 44.8% of answers; 3.64 citations per answer;
11.2% of answers say the documents do not answer the question (all 527 are answerable, so these
are retrieval or reading misses). Cost $0.24 (527 answer calls; decompositions reused from the docs-v1 check).

The first count was 49.7% with a valid citation: gpt-oss writes its own markers (`【2】`, `【1†L64-L70】`) in about
half the answers despite the prompt's `[2]`. The parser now accepts both and rewrites them to `[n]` in the answer
text; the numbers above were recomputed from the cached replies (no new calls).

## 12. Decisions (2026-12-06)

1. **Store location:** inside the folder, `<folder>/.redstring/`, with `.redstring/.gitignore` = `*`; `--db` kept;
   README warns about cloud-synced folders.
2. **Missing source** stays empty (NULL).
3. **Free-form answers** ship without an accuracy number; citation validity and gold-document coverage reported on
   the 527 tuning questions (section 4).
4. **`decompose-docs-v1`** passes if the 95% paired-bootstrap CI of its fact-recall difference to v2 on the tuning set
   has a lower bound above −3 points; otherwise tune on the tuning set only and retest once.
5. **Extraction** defaults to the news schema.
6. **No claims in `ask`** in v0.1.
7. **Benchmark code** moves to an unpublished `research/` folder; the wheel ships only user-facing code; `rapidfuzz`
   leaves the core dependencies.
8. **Light entity resolution** ("Sam Bankman-Fried" = "SBF", Phase 3 IDF caveat) moves to **Phase 6**.
