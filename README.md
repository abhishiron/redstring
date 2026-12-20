# Redstring

[![PyPI](https://img.shields.io/pypi/v/redstring-kg)](https://pypi.org/project/redstring-kg/)

*Connect the clues across your documents.*

Redstring is a small Python package and command-line tool for asking questions across a folder of your own documents
(`.md`, `.txt`, and PDF / DOCX with optional extras). Every answer cites the exact file and line range, or PDF page,
that it comes from. Indexing runs locally and free; answering uses an OpenAI-compatible LLM endpoint you choose, with
your own API key.

## What is Redstring?

**The problem.** Notes, meeting minutes, reports and policy documents pile up in folders. Search finds words, not
answers, and a plain chatbot answer cannot be checked. Questions such as "what did we decide about the Acme contract,
and did Acme owe us anything later?" need facts from several files, with dates and sources taken into account.

**What it does.** `redstring index <folder>` splits the files into chunks with their line and page positions and
embeds them on your machine. `redstring ask "<question>"` asks an LLM to split the question into 1–3 searches,
retrieves passages (giving priority to those from the sources and dates the question names), sends about 2,000 tokens
of them to the LLM, and prints an answer with `[n]` citations mapped back to file and line/page.

**Who it is for.** Someone with a few hundred documents on a laptop who wants cited answers without running a server
or a vector database: a researcher, analyst or small team working over notes, reports or regulations.

**Why it was built.** It is an AI-engineering portfolio project: a working, installable package (on PyPI as
`redstring-kg`) plus the evaluation behind it, from a public benchmark to a real 2,000-document corpus collected for
stress testing. The aim is to show measured engineering decisions, including the failures, rather than a product.

## Quick start

Requires **Python 3.11+**. Tested on Windows (local experiments) and Ubuntu (CI, Python 3.12).

```bash
pip install redstring-kg                 # add [pdf], [docx] or [pdf,docx] for those file types
```

Set **one** LLM provider key in your environment (Redstring reads keys from environment variables only):

```bash
export GROQ_API_KEY=...                  # or WANDB_API_KEY + WANDB_PROJECT, OPENROUTER_API_KEY, or REDSTRING_BASE_URL (below)
```

From a clone of this repository you can instead copy the template and load it into your shell. Redstring itself does
not read `.env`; `.env` is git-ignored, and `.env.example` holds no keys:

```bash
cp .env.example .env                     # fill in one key
set -a; source .env; set +a              # bash / zsh
# PowerShell: . .\scripts\load_env.ps1
```

Index the example folder in this repository (four small files; local, no API calls; the embedding model downloads
once) and ask a question:

```bash
redstring index examples/notes
cd examples/notes
redstring ask "What did we decide about the Acme contract, and did Acme owe us anything later?"
```

```
We agreed to renew the Acme Logistics contract for **two years** at a **5 % discount** off the current rate, rather
than the three-year renewal Acme originally requested[1]. The renewal was confirmed and signed on March 12[2].

Later, because Acme delivered three shipments in April that were each more than two days late, the service-credit
clause was triggered and Acme owed us a **€1,200 service credit** for that month[3].

Sources:
[1] meetings/vendor-call.md:6-15  Vendor call with Acme Logistics | Meetings | 2024-03-01
[2] 2024-04-02 budget review.md:1-6  Q2 budget review | 2024-04-02
[3] ops-log.txt:1-5  Operations log | Ops log | 2024-05-06
```

(A real run on the example folder, W&B `openai/gpt-oss-120b`, $0.0004 for the two calls. Another model or provider
will word the answer differently.)

To see what the model was given and how the question was split:

```bash
redstring ask "What did we decide about the Acme contract?" --show-context -v
redstring ask "What did we decide about the Acme contract?" --json      # citations, sub-queries, usage, latency
redstring inspect                                                       # index stats
```

## Python

```python
from redstring import Redstring

rs = Redstring("./my_notes")            # index lives in ./my_notes/.redstring/redstring.db
rs.index()
a = rs.ask("What did we decide about the vendor contract?")
print(a.text)
for c in a.citations:
    print(c.n, c.path, c.line_start, c.line_end, c.text[:80])
rs.ask("Did the March memo approve the budget?", style="label").text   # "Yes"
rs.extract(estimate_only=True)          # tokens and cost, no calls
rs.stats(); rs.documents(); rs.chunks("memos/2024-03.md"); rs.claims()
```

## Core capabilities

| command | what it does | cost |
|---|---|---|
| `redstring index <folder>` | reads `.md` / `.markdown` / `.txt` files (PDF / DOCX with the extras), chunks them and embeds them locally (fastembed, `BAAI/bge-small-en-v1.5`); re-running only processes new, changed and deleted files. `--embed-batch-size N` (default 32), `--chunker {words-v1,sentences-v2}`, `--db`, `--quiet` | free, no API calls (the embedding model downloads once) |
| `redstring ask "<question>"` | splits the question into 1–3 searches, retrieves passages, answers with `[n]` citations. `--style label` gives a short answer (Yes / No / a name); `--json`, `--show-context`, `-v`, `--budget`, `--profile`, `--provider`, `--model` | 2 LLM calls, cached |
| `redstring inspect` | stats; `inspect docs`, `inspect chunks <file>`, `inspect entities`, `inspect claims [<file>]` | free |
| `redstring extract` | optional and **separate from `ask`**: extracts claims (subject, relation, object, with the evidence sentence) into the index. Shows documents, chunks, calls and an approximate cost and asks before spending; `--estimate`, `--yes` | tokens |

Commands other than `index` find the index from the current folder upwards; `--db` points at one explicitly.

What is and is not in the package:

- **Ingestion:** Markdown, TXT (UTF-8); PDF (text layer only, `pypdf`) and DOCX (`python-docx`) as optional extras.
  Per-file isolation: a file that cannot be read or embedded is skipped with a reason, the run continues.
- **Chunking:** 100-word windows with 20 words of overlap (`words-v1`, the default), each with character, line and
  (for PDFs) page positions. `sentences-v2` is an opt-in alternative.
- **Embeddings:** local ONNX model via fastembed, `BAAI/bge-small-en-v1.5` (384 dimensions), stored as float32 in one
  SQLite file; search is brute-force cosine similarity over all chunk vectors.
- **Metadata-aware retrieval:** each file gets a title, source and date (from `metadata.jsonl`, front matter or the
  file name). Chunks whose source and date match what the decomposed question names are ranked first; the rest
  follow in vector order. This is a priority ordering, not a hard filter.
- **LLM-assisted query decomposition:** one call returns 1–3 sub-queries with the sources and dates the question
  names.
- **Evidence-grounded answering:** the answer prompt allows only the numbered passages, asks for a citation after each
  statement, and tells the model to say "The documents do not answer this." when they do not.
- **Citations:** `[n]` markers map to file and line range; PDF citations give page numbers (the PDF's own page labels
  when it has them).
- **Not implemented:** BM25 or any lexical / hybrid retrieval, re-ranking models, OCR, an approximate-nearest-neighbour
  index, an HTTP server or API, and knowledge-graph retrieval. (A read-only MCP server over stdio ships from 0.3.0;
  see below.) The claims and entities written by `extract` are stored,
  can be listed with `inspect` and are served by the MCP graph tools, but **`ask` does not read them**.

## How it works

```
question
  → decompose   (1 LLM call: 1–3 sub-queries, each with the sources and dates the question names)
  → retrieve    (per sub-query: cosine ranking over all chunks, chunks from matching sources/dates first)
  → pack        (2,000-token budget shared evenly between sub-queries, filled with the question's own ranking)
  → answer      (1 LLM call: numbered passages + question, "use only these passages, cite by number")
  → cited answer ([n] → file:lines or file p. N)
```

Details and a diagram of every component, including the separate `extract` branch:
[docs/architecture.md](docs/architecture.md).

The name `redstring-kg` comes from the project's start as a claim/knowledge-graph extraction experiment
([Phase 2](docs/phase2_results.md)). The question-answering path that shipped is decomposition plus metadata-aware
vector retrieval; the knowledge-graph experiments are described under [Research and development](#research-and-development).

## Main results (MultiHop-RAG test split)

**Test-split results:** the 1,789 held-out MultiHop-RAG test questions, never used for tuning, run once at frozen
commit `0513cf8`. Model `openai/gpt-oss-120b` via Hugging Face / Amazon Bedrock, temperature 0, label mode (exact
match). The main rows show the mean of 3 independent runs; the other rows ran once. Brackets give 95% bootstrap CIs.
**Overall** uses the test set's natural mix of question types (34% comparison, 32% inference, 23% temporal, 12% null).
**Type average** is the mean of the four type accuracies. Details: [docs/phase7_results.md](docs/phase7_results.md).

| system | overall | type average | comparison | inference | temporal | null | false refusals | $ / question |
|---|---|---|---|---|---|---|---|---|
| closed-book (no documents) | 49.4% (47.3–51.5) | 48.3% (46.1–50.5) | 29.7% | 79.2% | 38.6% | 45.8% | 34.6% | $0.00007 |
| plain vector RAG (2,000 tokens) | 68.0% (65.9–70.1) | 69.6% (67.6–71.6) | 48.5% | 91.9% | 55.7% | 82.5% | 21.1% | $0.00035 |
| **Redstring `ask` (v0.1 default)** | **82.2% (80.5–83.8)** | **81.8% (80.1–83.5)** | **77.1%** | **93.1%** | **73.9%** | **83.3%** | **3.5%** | $0.00056 |
| `ask --profile v0.2` (1 run) | 83.0% (81.2–84.7) | 83.0% (81.1–84.8) | 77.3% | 93.5% | 74.8% | 86.3% | 3.3% | $0.00056 |
| search-tool agent, same model (1 run) | 70.5% (68.4–72.7) | 65.2% (62.8–67.5) | 65.6% | 93.0% | 62.3% | 39.8% | 10.3% | $0.00077 |
| *reference: gold evidence given directly (answerable questions, 1 run)* | *87.1% (85.4–88.8)* | – | *86.3%* | *96.3%* | *75.5%* | – | *2.3%* | *$0.00010* |

- **`ask` beats vector RAG** by +14.2 points overall (CI +12.3 to +16.1; paired McNemar p < 1e-34 in each of the 3 run
  pairs). It is ahead by +28.7 on comparison and +18.2 on temporal; inference and null are equal. All four hypotheses
  fixed before the run were confirmed.
- **The gain is not memorisation.** On the 901 questions the model gets wrong without documents, `ask` leads vector RAG
  by +19.0 points (+16.0 to +22.1).
- **Little room left in retrieval.** Given the gold evidence directly, the model answers 87.1% of answerable questions,
  5.1 points above `ask`. On temporal questions the oracle is no better than `ask`.
- **Cost:** `ask` spends about $0.0014 extra per extra correct answer compared with vector RAG (2 LLM calls, about
  2,900 tokens per question).
- **Caveats:** one benchmark (English news), one model, one host; scores are exact-match labels, not free-form answers.

## Engineering work and measured results

Each number below names the package version, data and configuration that produced it. The real-corpus experiments
(indexing stress test, retrieval and answer evaluation) were run in a separate experiment workspace that is not part
of this repository; the write-up is in [docs/technical_case_study.md](docs/technical_case_study.md).

### Public benchmark: MultiHop-RAG (v0.1 pipeline)

Development numbers (the test-split results are under Main results above). On 200 fixed MultiHop-RAG dev questions (news questions across several articles; `--style label`, gpt-oss-120b on W&B,
temperature 0) the decomposition + source/date-aware pipeline answers **84.0%** (168/200) correctly (95% CI 78–89) against
68.5% (137/200) for plain vector search. The same 200 answers are reproduced through the public package
([docs/phase4_package_design.md](docs/phase4_package_design.md)). One benchmark, one model, English news.

### Indexing memory: v0.2.0 → v0.2.1

Real PDF and DOCX chunks often reach the embedding model's 512-token limit. With 0.2.0's default of 256 texts per
embedding call, indexing 97 real documents peaked at **9,719 MB** resident memory on a 16 GB laptop, and a first
attempt at a larger run (by the timeline also at batch 256; not logged) was stopped by the memory watchdog when
available RAM fell to 194 MB. 0.2.1 embeds 32 texts
per call by default.

Controlled before/after on the same 100-file corpus slice ("Stage A", same laptop, CPU only):

| | 0.2.0 (default batch 256) | 0.2.1 (default batch 32) |
|---|---:|---:|
| Documents indexed / scanned PDFs skipped / ignored | 97 / 2 / 1 | 97 / 2 / 1 |
| Chunks | 15,237 | 15,237 |
| Peak RSS | 9,719 MB | **1,741 MB (−82%)** |
| Wall time (one run each) | 34.0 min | 19.5 min |

Equivalence check: all 97 documents had identical fingerprints, titles, sources, dates and chunk counts, and all
**15,237 chunks** had identical text, character/line offsets and pages and **byte-identical embedding vectors**. The
release also changed lone-surrogate handling, per-file error isolation and `extract` for PDF/DOCX, and the test
environment had a pypdf patch bump; none of those changes the embedding batch, and the identical index shows the
input to the embedder did not change. The memory and time difference is attributed to the batch size. One run per
version; the wall-time gain was not investigated separately.

### Real-corpus scale

- **Collected:** 2,000 public documents (700 text PDFs, 300 complex PDFs, 50 scanned PDFs, 400 DOCX, 300 Markdown,
  250 TXT; 133 source organisations), **2.69 GB**, **42,172 PDF pages** (sum of the collection manifest's page
  counts, scanned PDFs included).
- **Indexed:** a cumulative subset, **"Stage B": 487 documents**, 68,906 chunks, about **5.5 million words**
  (5,502,986), 12 scanned PDFs skipped as having no text layer. Built with 0.2.0 and the embedding batch size set to
  32 at run time (the value 0.2.1 later made the default): 98 minutes, peak RSS 2,345 MB, index about 273 MB (272.8 MB database file), SQLite
  `integrity_check` ok, document and chunk counts matching the run log.
- **Not indexed:** the remaining ~1,500 documents. Larger stages were dropped as adding little evidence for the cost on
  this laptop; nothing here claims the full 2,000 were indexed.

### Retrieval and answers on real documents (Test 3)

40 frozen questions written against the Stage B corpus: 30 answerable, 7 that should be declined (true abstention)
and 3 with a false premise. Default `ask()` of 0.2.1 (profile `v0.1`, 2,000-token context), Groq
`openai/gpt-oss-120b`, temperature 0, one run.

Retrieval (automatic, 30 answerable questions):

| | Result |
|---|---|
| Gold document ranked first | 30/30 |
| Exact evidence quote inside the 2,000-token context | 25/30 |

Answers, **owner-adjudicated** (manual verdicts of each answer against its cited passages):

| Category | Result |
|---|---|
| Answerable: correct and grounded | **28/30** |
| True abstention: correctly declined | **7/7** |
| False premise: fully corrected | **2/3**, 1/3 partial (Q037) |

Answers, **automatic regex rubric** (written before any answer was read; labels unchanged, not merged with the above):

| Category | Labels |
|---|---|
| Answerable (30) | 23 correct-grounded, 4 correct with weak citation, 2 partial, 1 unnecessary abstention |
| True abstention (7) | 6 abstained, 1 review |
| False premise (3) | 1 corrected, 1 refused only, 1 review |

The two answer tables differ because the rubric missed correct paraphrases and once passed a wrong answer (Q014). Caveats: most answerable questions name or describe their
source document, so finding the document is easier than in open-ended search, and the hard part is getting the exact
passage into the context. The set is small (one question moves a category by 3–33 points), uses one model, one
profile and one context budget, and has no confidence intervals.

## Known limitations

- **Context packing is the weak point.** In 5 of 30 answerable questions the right document was retrieved but the
  passage holding the answer was not packed into the 2,000-token context. Two of these became answer failures:
  **Q014** (the model gave a plausible but wrong "first step") and **Q024** (a table on another page was not packed,
  so the model honestly declined). Long documents (a 23-page report, an 1,800-line design document) were the worst
  cases.
- **Generation can under-use good evidence.** In **Q037** the correcting passage was cited, yet the answer did not
  state plainly that the question's premise was wrong.
- **Similar documents.** Near-identical notices (for example several Federal Register or legislative notices of one
  type) can fill the context. In Test 3 the model did not use the misleading ones, but the risk grows with corpora full
  of templates, and the source/date priority depends on the decomposer naming the right source: in one case it chose a
  similar but wrong source and the gold document dropped out of the context.
- **Retrieval approach.** Dense vectors from one small English model; no lexical matching, so exact codes, section
  numbers and rare identifiers depend on the embedding. Brute-force search loads all vectors: comfortable up to about
  200,000 chunks.
- **`extract` is not part of `ask`.** Claim/entity extraction is a separate, paid command; its output does not change
  any answer.
- **Evaluation.** Small question sets; one model per evaluation; the MultiHop-RAG number is for the short `label`
  style, not free-form answers; Test 3 verdicts are partly manual.
- **Inputs.** No OCR (scanned PDFs are skipped), no `.doc`, no HTML; tables and multi-column PDFs lose layout. Dates
  come only from metadata, front matter or the file name (see below).
- **Operation.** One local user per index; no server; an interrupted index run re-embeds its unfinished group.

## Project status

**Current version: 0.4.0** (2026-12-20), on PyPI as `redstring-kg`. Stable: indexing (text, PDF, DOCX), the default
`ask` path (profile `v0.1`), citations, `inspect`. MCP server (`search`, `get_document`, `ask`) with one-command
setup (below), since 0.3.0. New in 0.4.0: graph tools on indexes built with `redstring extract` (no measured answer
benefit on MultiHop-RAG). Opt-in: `--profile v0.2` and `--chunker sentences-v2` (measured,
not better enough to be defaults). Experimental and off by default: `scope_check`, `conflict_check`,
`grade_evidence` (each failed its own acceptance test; see [CHANGELOG.md](CHANGELOG.md)). `extract` works; `ask` does not
use its claims (the graph tools do). No further features are planned for this portfolio version; ideas are listed under Future scope.
Further answer-stage fixes are being evaluated on a separate branch.

---

## Use from Claude Desktop, Cursor or Claude Code (MCP)

Redstring can run as an [MCP](https://modelcontextprotocol.io) server, so an AI assistant can search and read your
documents with citations. Install once, then one command per client:

```bash
pipx install "redstring-kg[mcp,pdf,docx]"       # or: pip install "redstring-kg[mcp]" in a venv
redstring setup claude-desktop ~/notes          # or: cursor, claude-code
```

Then restart the client (Claude Desktop: quit it completely and start it again). On its first start the server
indexes the folder in the background: it answers right away from what is indexed so far, and every result carries
`indexing: {state, done, total}` until it has finished. Indexing is local and free, but a big folder takes minutes
(about 11–14 chunks a second on a laptop CPU, up to ~1.7 GB RAM on long PDFs). Each later start indexes only new
and changed files.

What `setup` does:
- **claude-desktop / cursor:** adds an `mcpServers` entry to the client's config file. The entry runs this
  installation's `redstring` by absolute path with `mcp --folder <folder>`. It makes a timestamped backup of the
  existing file first, keeps every other entry, writes atomically and prints the undo command. If it can't find the
  config file, or finds several, it lists the paths it checked and asks for `--config PATH`. On Windows it checks
  both the standard location and the Microsoft Store one (see Manual setup below). A different entry with the same name is replaced only with `--force`; use
  `--name` for a second folder.
- **claude-code:** runs `claude mcp add --scope user ...` (or prints the command if `claude` is not on your PATH).
- **No API key is written** unless you pass `--env GROQ_API_KEY=...` (or another provider variable); it is then stored
  in plain text in the client's config, and `setup` warns you. `search` and `get_document` need no key; only `ask` does.
- `--allow-index` adds an `index_new_files` tool: the assistant can re-index the folder on request (no path
  arguments; only that folder).
- uvx instead of pipx: `uvx --from "redstring-kg[mcp]" redstring setup claude-desktop ~/notes --uvx` (the entry then
  runs the server through `uvx`, because uv may clear its cached environment).

| tool | what it does | cost |
|---|---|---|
| `search(query, k, offset, source, date_from, date_to)` | always k passages ranked by similarity, even when none is relevant, with `doc_id`, title, source, date, line range and `score` (no fixed score means relevant: read the passages); `source` (a publisher name as passages show it) / dates rank matching passages first, and when at least k match all results come from them; page with `next_offset` | free: local, no LLM call |
| `get_document(doc_id, start_line, max_lines)` | the text of one **indexed** document, by lines (line numbers match citations); page with `next_start_line` | free: local, no LLM call |
| `ask(question)` | `redstring ask` with the default profile: answer with `[n]` citations | 2 LLM calls on your key (about $0.0006 with gpt-oss-120b) |
| `resolve_entity(name, limit)` | entity ids for a name: exact, then every word in the name, then similar spelling; **no aliases** ("SBF" does not find "Sam Bankman-Fried") | free: local, no LLM call |
| `facts_about(entity_id, relation, limit, offset)` | claims where the entity is subject or object, each with its evidence (`doc_id`, character and line range as in `get_document`, text), status and `confidence`; `coverage` = extracted / all documents | free: local, no LLM call |
| `path_between(a_id, b_id, max_hops, limit)` | shortest chains (1-3 hops) of asserted claims between two entities, one claim with evidence per hop; dates, money and quantities are never in the middle; stops at 100,000 visited edges (`truncated`) | free: local, no LLM call |

**Graph tools: on indexes built with `redstring extract`.** `resolve_entity`, `facts_about` and `path_between` appear
only when the index has claims when the server starts (or always with `redstring mcp --graph-tools`; they then say
the index has no claims). After running `redstring extract`, restart the client so the server starts again and
lists them. `confidence` is `high` / `medium` / `low` from where the two names were found (same sentence, adjacent,
elsewhere in the document) and how many documents state the same claim. It is an uncalibrated ranking, **not a
probability**: syndicated news repeats one story across outlets, which inflates the document count, and the
distance says where the names are, not whether the relation is right. On the 4,081 MultiHop-RAG claims: 136 high,
2,793 medium, 1,152 low.

**No measured answer benefit on MultiHop-RAG.** In a three-way agent test (gpt-oss-120b, frozen 200 dev questions,
[docs/phase6_results.md](docs/phase6_results.md)): no tools 52.0%, `search` 68.0%, `search` + graph tools 71.5%
(+3.5 points, McNemar p = 0.32: no difference shown; 200 questions detect only about 8+ points). The agent offered
graph tools called them on 0 of 200 questions, so they serve as exploration tools: facts about an entity with
evidence spans you can check.

- **Read-only tools:** they read through a SQLite `query_only` connection. With `--folder`, a background indexer
  (the normal `redstring index` code, `.redstringignore` respected, nothing outside the folder) is the only writer.
  One writer per index across processes: if another server or a `redstring index` run holds the folder's lock, this
  server only reads and reports `indexing: {state: "other process"}`. If indexing fails, the tools keep answering from
  the existing index and report `indexing: {state: "failed", reason}`. The tools reload when the index changes
  (checked at most every 30 s). `redstring mcp --db PATH` (no `--folder`) never indexes. `ask` writes the reply cache.
- **Only indexed documents can be read.** `get_document` looks the `doc_id` up in the index; any other path (`../`,
  absolute paths, ignored files, the database) is "not a document in this index". A stored path that resolves outside
  the folder (for example through a symlink) is refused, and a file changed since indexing is reported instead of
  served.
- **Untrusted text:** every result says `untrusted_content: true`; document text is only in `text` fields (graph
  tools: also entity names, `object_text` and `properties`), and the server tells the client to treat it as data,
  never as instructions.
- `ask` needs one provider key **in the server's environment** (the client's config); without it, `ask` returns an
  error saying which variables to set.
- The server answers `initialize` in about 2.2 s on the test laptop; the first search then loads the index and the
  embedding model (about 2 s for 13,441 chunks).

**Partly tried in the real apps:** the server runs in Claude Desktop (Microsoft Store install, Windows), and the
Store install's config and log locations were checked on that machine. `setup` itself is tested against temporary
copies of the config formats only. Cursor's config path and format are not yet checked against Cursor's
documentation.

### Manual setup (fallback)

Use absolute paths in all three clients. On Windows the command is the venv's `Scripts\redstring.exe`; in JSON,
write backslashes as `\\`.

**Claude Code**

```bash
claude mcp add --transport stdio redstring -- redstring mcp --folder /abs/path/notes
# with a key for ask (--env before --transport, so the server name is not read as another KEY=value):
claude mcp add --env GROQ_API_KEY=... --transport stdio redstring -- redstring mcp --folder /abs/path/notes
```

**Claude Desktop** — Settings > Developer > Edit Config opens `claude_desktop_config.json`. Quit Desktop completely
and start it again after editing. Server output is in `mcp-server-<name>.log` (`mcp-server-redstring.log` for the
default name).

| | config folder | log folder |
|---|---|---|
| macOS | `~/Library/Application Support/Claude/` | `~/Library/Logs/Claude/` |
| Windows, standard install | `%APPDATA%\Claude\` | `%APPDATA%\Claude\logs\` |
| Windows, Microsoft Store install | `%APPDATA%\Claude\` | `%LOCALAPPDATA%\Claude\logs\` |
| Windows, Store install with virtualised storage | `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude\` | `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Local\Claude\logs\` |

The Store row was checked on one machine. The last row is where Windows redirects a Store app's files when it does
not write to the real folders; it was not seen on that machine. If in doubt, Edit Config in the app opens the right
file.

```json
{
  "mcpServers": {
    "redstring": {
      "command": "/abs/path/to/venv/bin/redstring",
      "args": ["mcp", "--folder", "/abs/path/notes"],
      "env": {"GROQ_API_KEY": "only if you want ask"}
    }
  }
}
```

Desktop does not inherit your shell's environment. A key in this file is stored in plain text; leave `env` out if
you only need `search` and `get_document`.

**Cursor** — the same `mcpServers` JSON in `~/.cursor/mcp.json` (all projects) or `.cursor/mcp.json` (one project).
(Not yet checked against Cursor's current documentation or tried in Cursor.)

## Dates, sources and titles

Questions like "what did the team wiki say in March?" work better when files carry a **source** and a **date**.
Each field is taken from the first of:

1. `metadata.jsonl` in the folder root, one line per file:
   `{"path": "exports/call-17.txt", "title": "Call with Acme", "source": "Sales calls", "date": "2024-03-01"}`
2. YAML front matter at the top of a file:
   ```markdown
   ---
   title: Vendor call
   source: Meetings
   date: 2024-03-01
   ---
   ```
3. A date in the file name (`2024-03-01 notes.md`, `report_20240301.txt`); the title from the first `# Heading`,
   else the file name. **The file-name date is a guess:** numbers in a name that only look like a date (a report or
   case number such as `RS-20240301-7.pdf`) are read as one. A `metadata.jsonl` entry or front matter overrides it.

PDF and DOCX files (with the extras below) follow the same order; they have no front matter, a DOCX title falls back
to its first Title / Heading 1 paragraph (else its first paragraph if under 200 characters), and their embedded
properties (creation date, title, author) are not used.

A file's modification time is **never** used as its date: it changes on copy, sync and checkout. Without metadata
everything still works; questions just cannot be narrowed by source or date. `redstring inspect` shows how many
files have each field.

## LLM providers

Any OpenAI-compatible chat endpoint. Keys come from environment variables only: there is no `--api-key` flag, and
keys are never written to the index, the cache or logs.

| provider | set | default model |
|---|---|---|
| W&B Inference | `WANDB_API_KEY`, `WANDB_PROJECT=<team>/<project>` | `openai/gpt-oss-120b` |
| Groq | `GROQ_API_KEY` | `openai/gpt-oss-120b` |
| OpenRouter | `OPENROUTER_API_KEY` | `openai/gpt-oss-120b` |
| any endpoint (vLLM, Ollama, LiteLLM, ...) | `REDSTRING_BASE_URL`, `REDSTRING_MODEL`, `REDSTRING_API_KEY` if it needs one | — |

With several keys set, the first in the table is used; `REDSTRING_PROVIDER` / `--provider` and `REDSTRING_MODEL` /
`--model` choose. One run uses one provider: Redstring never switches to another provider on errors.

## Privacy

- **What leaves your machine:** for `ask`, the question and the retrieved passages (about 2,000 tokens) go to the
  provider you chose; for `extract`, the full text of each document. `index` and `inspect` send nothing. The
  embedding model is downloaded once from Hugging Face.
- **No telemetry**, no analytics, no update checks.
- Tracing is off. `pip install "redstring-kg[tracing]"` plus `REDSTRING_TRACING=1` and your `LANGFUSE_*` keys sends
  traces to your own Langfuse project.
- Everything Redstring stores is in `<folder>/.redstring/`: the index and a cache of model replies, which contain
  text from your documents. Deleting that folder removes all of it. It has its own `.gitignore` so it is never
  committed. **If the folder is synced (Dropbox, OneDrive, iCloud, Google Drive), `.redstring/` is synced too**;
  use `--db` to keep the index elsewhere if that matters.

## PDF and DOCX (optional extras, from 0.2.0)

```bash
pip install "redstring-kg[pdf,docx]"      # or just [pdf] (pypdf) or [docx] (python-docx)
redstring index ./reports                 # .pdf and .docx files are indexed next to .md / .txt
redstring ask "What did the Q3 review conclude?"
```

```
[1] q3-review.pdf p. 4–5  Q3 review | 2026-10-02
[2] 2026-09-14 minutes.docx:12-18  Minutes | 2026-09-14
```

Without the extra, such files are listed as skipped by `redstring index` with the install hint; nothing else
changes. Citations for a PDF give its pages (`report.pdf p. 2–3`), using the PDF's own page labels when it defines
them (`p. iv`), else page positions; `--json` says which (`page_numbering`) and keeps line ranges in the extracted
text. DOCX is cited by line. Extracted text is cleaned: ligatures (`ﬁ`) become plain letters; in PDFs, page
headers/footers repeated on 30% of pages (documents of 4+ pages) and contents dot-leader lines are dropped, and words
hyphenated at a line end are rejoined (`representa-⏎tion` → `representation`; `comma-⏎separated` stays hyphenated).
Lone surrogate characters produced by pypdf for some fonts become U+FFFD. A PDF/DOCX fingerprint includes the
extractor version, so files indexed by an older extractor are re-extracted on the next `index`. Limits:

- **Scanned PDFs:** no OCR. A PDF without a text layer is skipped as `no text layer (scanned?)`.
- **Password-protected PDFs** are skipped (`encrypted PDF`); PDFs with only an owner password open normally.
- **Complex tables and merged cells:** text comes out in the library's reading order; cell spans and alignment are
  lost. DOCX tables become one `a | b` line per row, lines within a cell joined with `; `.
- **Multi-column layouts:** columns can interleave in the extracted text.
- **Images, charts, text boxes, DOCX headers/footers, comments, footnotes and tracked changes** are not read.
- `.doc` (binary Word) is not supported.

**Upgrading from 0.1.x.** Opening an existing index with 0.2.x migrates it to index schema 2 (adds page columns;
your text files are not re-embedded). **0.1.x cannot read a migrated index**: it stops with "built with other
settings"; to go back, delete `.redstring/` and index again with 0.1.x. Indexes built by 0.2.0 work unchanged in
0.2.1.

## Indexing at scale

The largest index built (Stage B above): 487 real documents / 68,906 chunks / 5.5 M words in about 98 minutes on one
16 GB Windows laptop, CPU only (embedding 5,419 of 5,890 s, about 92%), peak memory about 2.3 GB, index about 273 MB (database file). Built with
0.2.0 and the embedding batch size set to 32, which is the 0.2.1 default. `--embed-batch-size` /
`index(embed_batch_size=)` change it; larger values need much more RAM on long chunks.

- **A bad file doesn't stop the run.** A file that cannot be read or embedded is listed as `skipped` with the
  reason, the others are indexed; a file that was indexed before keeps its previous version
  (`re-read failed, kept previous version: …`).
- **No resume within a group; interrupt = rerun.** Chunks are embedded and committed in groups of up to 2,048; an
  interrupted run keeps the committed groups, and running `index` again re-checks every file and embeds the rest.
- Every run re-reads every file (to compare fingerprints), and holds the text of all new chunks in memory before
  embedding (about 20 MB per 1,000 chunks).
- Embedding on a CPU is the main cost: about 11–14 chunks a second on the test laptop.

## The v0.2 answer profile (opt-in)

`redstring ask "..." --profile v0.2` turns on the Phase 5 answer fixes ([docs/phase5_design.md](docs/phase5_design.md));
`--set KEY=VALUE` overrides one setting. v0.1 stays the default.

**Held-out result (Round 3, 15 held-out questions, graded blind; [docs/phase5_round3_results.md](docs/phase5_round3_results.md)).**

| | v0.1 | v0.2 |
|-|------|------|
| mean score (0–10) | 8.27 | 8.53 |
| pass (score ≥ 8) | 12/15 | 13/15 |
| preferred | 5 | 5 (5 ties) |

On the frozen 200 MultiHop-RAG questions (label mode) v0.2 scores 85.0% (170/200) vs v0.1 84.0% (168/200), within noise (exact McNemar
p = 0.77). v0.2 did not meet the pre-set rule for becoming the default:
- It was not preferred on more questions.
- On one question it scored 5 points lower: it called two figures from different periods "directly comparable".

What v0.2 does improve:
- Every answer sentence is cited (v0.1 left 7 of 38 uncited on Round 3).
- It says "not recorded" for an event dated after the newest document.
- It puts more of the needed facts in context (+4.9 points fact recall on MultiHop-RAG tuning questions).

On 15 questions, overall answer quality cannot be told apart. Neither version should be trusted on whether
something has or has not happened since the last document. Both said the pilot "never" used real data when the
documents stop in March.

Its limits:

- **The citation check reads words, not meaning.** It compares a sentence's numbers, dates, quoted phrases and
  names with the passages it cites. It cannot judge a paraphrase, and on news text most of the sentences it flags
  are in fact supported (an LLM judge called about two thirds of them supported). So it only moves a citation when
  another passage contains the sentence's numbers, dates and quoted items; sentences it cannot fix are left as
  written and listed in `--json` (`unsupported_count`, `verification`), not marked in the answer
  (`--set mark_unsupported=true` marks them).
- `--verify` adds one LLM call (same model) for the sentences the word check cannot judge; it costs about 20% more
  per question and is a check by the same model, not an independent one.
- **Answers without citations.** The model sometimes answers with no citation at all, mostly "the documents do not
  establish this" answers. v0.2 then asks once more with a reminder (one extra call, only for those answers); if the
  answer is still uncited it is returned as is, with `uncited: true` in `--json`.
- The date note relies on the dates the decomposition finds in the question; a date it misses gets no note. A
  question about an event after the newest document should be answered "not recorded", but this is a prompt rule,
  not a guarantee.
- The recency boost only applies when the decomposition flags a "latest / current" question.
- Sentence-aware chunks (`redstring index <folder> --chunker sentences-v2`, a new index) put more of the needed
  facts in context on MultiHop-RAG (+9.6 points fact recall) but did not hold label-mode accuracy within the
  non-regression bound (83.5% vs 84.0%, 167 vs 168 of 200; 95% CI down to −5 points), so they are an option, not the default.
- The regression set (26 questions from user testing) was also the design set, graded by Claude Code; it shows no
  more than that nothing obvious broke. The decisive test was the held-out Round 3, graded independently.

---

## Research and development

The package grew out of a research project; its phases and results are in `docs/`:

- **Phase 1** baseline: vector search, 68.5% (137/200) on the 200 MultiHop-RAG dev questions
  ([docs/phase1_baseline.md](docs/phase1_baseline.md)).
- **Phase 2** claim extraction with gpt-oss-120b: Re-DocRED micro F1 0.238 end to end; 4,081 claims from 609 news
  articles for $1.92, 72.5% correct (29 of 40 sampled; [docs/phase2_results.md](docs/phase2_results.md)).
- **Phase 3** retrieval: decomposition + source/date-aware search, 84.0% (168/200); the claim-graph entity index adds no
  answer value on MultiHop-RAG, whose questions span named articles rather than chains of relations, so it was not
  put into `ask` ([docs/phase3_retrieval.md](docs/phase3_retrieval.md)).
- **Phase 4** this package ([docs/phase4_package_design.md](docs/phase4_package_design.md)).
- **Phase 5** answer-quality profile v0.2 and three experimental checks ([docs/phase5_summary.md](docs/phase5_summary.md)).
- **Phase 7** final evaluation on the held-out test split (1,789 questions): `ask` 82.2% vs vector RAG 68.0%,
  closed-book 49.4% ([docs/phase7_results.md](docs/phase7_results.md)).
- **0.2.1** real-corpus stress test and memory fix ([docs/v0.2.1_design.md](docs/v0.2.1_design.md),
  [docs/technical_case_study.md](docs/technical_case_study.md)).

### Layout

```
src/redstring/   the published package (user-facing code only)
  api.py, cli.py Redstring class and the redstring command
  ingest.py      files, metadata, chunks with positions          store.py   the SQLite index
  loaders.py     PDF / DOCX text extraction and cleaning         vector.py  chunk windows, local embeddings
  ask.py         ask pipeline and citations                      retrieval.py  source/date parsing, ranking
  decompose.py   question decomposition                          answer.py  answer prompts, context packing
  profiles.py    answer settings (v0.1 default, v0.2 opt-in)      verify.py  word-level citation check (v0.2)
  llm.py         every LLM call: providers, cache, optional tracing
  extract.py ... claim extraction (Phase 2); extract_folder.py runs it over an index (not used by ask)
research/        benchmark code, not published; imports the package (python -m research.evaluate ...)
data/splits/     frozen dev/test split, committed, never edited
tests/           pytest, no network
docs/            design notes, results, architecture, case study, demo script
```

### Dev setup

```bash
pip install -e ".[dev,pdf,docx]"   # editable install also puts research/ on the path
cp .env.example .env               # keys for the research runs; never committed
pytest -q
```

CI (GitHub Actions) runs `deptry` and the test suite, then builds the wheel, installs it into a clean environment and
indexes the example folder. `ask` and `extract` are not run in CI (no API keys).

Datasets download on first use into `data/raw/` (git-ignored). MultiHop-RAG questions are split by type, seed 0:
767 dev / 1,789 test; tuning only on dev, the test split is touched once for final numbers
(`tests/test_data.py` pins the split file's hash). Research runs pin `--provider` and cache every reply in
`.redstring/cache`; `REDSTRING_CACHE_ONLY=1` turns a cache miss into an error instead of an API call.

### Future scope (not built)

- **Context packing:** select passages within a long document by more than rank order (the main Test 3 failure).
- **Lexical or hybrid retrieval** for exact identifiers, section numbers and codes.
- **Streaming ingest:** extract and embed file by file instead of holding every new chunk's text until embedding.
- **Resumable indexing:** checkpoints within a run, so an interrupted group need not be embedded again.
- **Query-time memory:** search loads the full vector matrix; very large indexes would need a memory-mapped or
  approximate index.

### LiteLLM (research runs only)

Optional local proxy in front of Groq, in its own git-ignored venv:
`py -3.13 -m venv .litellm-venv; .litellm-venv\Scripts\python -m pip install "litellm[proxy]==1.112.0"`, then
`.\scripts\start_litellm.ps1` and `python -m research.evaluate --provider litellm --model redstring-main ...`.
A LiteLLM run never falls back to a direct provider; its answers are cached separately.

### Naming

A different PyPI project is named `redstring`; installing both in one environment would clash on the import name.
