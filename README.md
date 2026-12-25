# Redstring

*Connect the clues across your documents.*

[![PyPI](https://img.shields.io/pypi/v/redstring-kg)](https://pypi.org/project/redstring-kg/) [![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://pypi.org/project/redstring-kg/) [![CI](https://github.com/abhishiron/redstring/actions/workflows/ci.yml/badge.svg)](https://github.com/abhishiron/redstring/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[Website](https://redstring.quest) · [PyPI](https://pypi.org/project/redstring-kg/) · [Results](docs/phase7_results.md) · [Architecture](docs/architecture.md)

Redstring is a small Python package and command-line tool for asking questions across a folder of your own documents
(`.md`, `.txt`, and PDF / DOCX with optional extras). Every answer cites the exact file and line range, or PDF page, that it comes from. Indexing runs locally and
free; answering uses an OpenAI-compatible LLM endpoint you choose, with your own API key. It works in the terminal,
from Python, or as an MCP server in Claude Desktop, Cursor or Claude Code. More background: [docs/overview.md](docs/overview.md).

## Example

Asked over the four small files in [examples/notes](examples/notes): *"What did we decide about the Acme contract,
and did Acme owe us anything later?"*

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

## Quick start

Requires **Python 3.11+**. Tested on Windows (local experiments) and Ubuntu (CI, Python 3.12).

On your own folder of notes, PDFs or Word files: install, then set a provider key (Groq here; others in
[docs/providers.md](docs/providers.md)). A key set like this lasts only until the terminal window is closed.

```bash
pip install redstring-kg                 # PDF and Word files: pip install "redstring-kg[pdf,docx]"
```

macOS / Linux:

```bash
export GROQ_API_KEY=your-key
```

Windows PowerShell:

```powershell
$env:GROQ_API_KEY = "your-key"
```

Then, in the same window (`redstring search` needs no key):

```bash
redstring index ~/Documents/notes        # your folder; local, no API calls; the embedding model downloads once
cd ~/Documents/notes
redstring ask "What did we decide about the vendor contract?"
```

**Try it on the sample notes.** The four example files are in this repository, not in the pip package:

```bash
git clone https://github.com/abhishiron/redstring
cd redstring
redstring index examples/notes
redstring map examples/notes --open    # free: writes map.html, a page of how the notes connect
cd examples/notes
redstring ask "What did we decide about the Acme contract, and did Acme owe us anything later?"
```

The map of the example notes, with the link between the vendor call and the ops log open (a line means similar
passages, not a proven fact):

![Redstring map of the four example notes: the vendor call and the ops log are linked, and their two passages about late Acme shipments are shown](https://raw.githubusercontent.com/abhishiron/redstring/main/docs/images/map_example_notes.png)

Apart from setting the key, these commands work as written in bash, zsh and Windows PowerShell. Set **one** provider
key; Redstring reads keys from environment variables only. To keep a key after the window is closed, see
[docs/providers.md](docs/providers.md). Loading keys from a `.env` file, including on PowerShell:
[docs/dev.md](docs/dev.md). PDF and DOCX: [docs/pdf_docx.md](docs/pdf_docx.md). Dates, sources and titles: [docs/metadata.md](docs/metadata.md).

## Use with Claude Desktop, Cursor or Claude Code

```bash
pipx install "redstring-kg[mcp,pdf,docx]"       # or: pip install "redstring-kg[mcp]" in a venv
redstring setup claude-desktop ~/notes          # or: cursor, claude-code
```

Then restart the client (Claude Desktop: quit it completely and start it again). The server indexes the folder in the
background on first start and answers from what is indexed so far.

| tool | what it does | cost |
|---|---|---|
| `search` | passages ranked by keyword (BM25) and vector search combined, with title, source, date, line range and score | free: local, no LLM call |
| `get_document` | the text of one indexed document, by lines (line numbers match citations) | free: local, no LLM call |
| `ask` | `redstring ask` with the default profile: answer with `[n]` citations | 2 LLM calls on your key |

Graph tools (`resolve_entity`, `facts_about`, `path_between`) appear on indexes built with `redstring extract`.
Cursor: not yet tried in Cursor. Everything else (what `setup` changes, manual config, log folders, uvx, read-only
behaviour, untrusted content, graph tools): [docs/mcp.md](docs/mcp.md).

## How it works

```
question
  → decompose   (1 LLM call: 1–3 sub-queries, each with the sources and dates the question names)
  → retrieve    (per sub-query: vector and keyword (BM25) rankings fused, chunks from matching sources/dates first)
  → pack        (2,000-token budget shared evenly between sub-queries, filled with the question's own ranking)
  → answer      (1 LLM call: numbered passages + question, "use only these passages, cite by number")
  → cited answer ([n] → file:lines or file p. N)
```

Indexing (chunking and local embeddings into one SQLite file) and the separate `extract` branch are described, with a
diagram of every component, in [docs/architecture.md](docs/architecture.md).

## Results (MultiHop-RAG test split)

The 1,789 held-out MultiHop-RAG test questions, never used for tuning, run once at frozen commit `0513cf8`. Model
`openai/gpt-oss-120b` via Hugging Face / Amazon Bedrock, temperature 0, label mode (exact match). The main rows show
the mean of 3 independent runs; the other rows ran once. Brackets give 95% bootstrap CIs. **Overall** uses the test
set's natural mix of question types (34% comparison, 32% inference, 23% temporal, 12% null). **Type average** is the
mean of the four type accuracies. **These held-out results were measured with the v0.1 method** (vector ranking, the
default up to 0.4.1). The 0.5.0 default (hybrid ranking) has not been run on the test split; its development results
are [below](#050-hybrid-ranking-development-results-not-held-out).

| system | overall | type average | comparison | inference | temporal | null | false refusals | $ / question |
|---|---|---|---|---|---|---|---|---|
| closed-book (no documents) | 49.4% (47.3–51.5) | 48.3% (46.1–50.5) | 29.7% | 79.2% | 38.6% | 45.8% | 34.6% | $0.00007 |
| plain vector RAG (2,000 tokens) | 68.0% (65.9–70.1) | 69.6% (67.6–71.6) | 48.5% | 91.9% | 55.7% | 82.5% | 21.1% | $0.00035 |
| **Redstring `ask`, v0.1 method (the 0.4 default)** | **82.2% (80.5–83.8)** | **81.8% (80.1–83.5)** | **77.1%** | **93.1%** | **73.9%** | **83.3%** | **3.5%** | $0.00056 |
| `ask --profile v0.2` (1 run) | 83.0% (81.2–84.7) | 83.0% (81.1–84.8) | 77.3% | 93.5% | 74.8% | 86.3% | 3.3% | $0.00056 |
| search-tool agent, same model (1 run) | 70.5% (68.4–72.7) | 65.2% (62.8–67.5) | 65.6% | 93.0% | 62.3% | 39.8% | 10.3% | $0.00077 |
| *reference: gold evidence given directly (answerable questions, 1 run)* | *87.1% (85.4–88.8)* | – | *86.3%* | *96.3%* | *75.5%* | – | *2.3%* | *$0.00010* |

- **`ask` beats vector RAG** by +14.2 points overall (CI +12.3 to +16.1; paired McNemar p < 1e-34 in each of the 3 run
  pairs). It is ahead by +28.7 on comparison and
  +18.2 on temporal; inference and null are equal. All four hypotheses fixed before the run were confirmed.
- **The gain is not memorisation.** On the 901 questions the model gets wrong without documents, `ask` leads vector RAG
  by +19.0 points (+16.0 to +22.1).
- **Little room left in retrieval.** Given the gold evidence directly, the model answers 87.1% of answerable questions,
  5.1 points above `ask`. On temporal questions the oracle is no better than `ask`.
- **Cost:** `ask` spends about $0.0014 extra per extra correct answer compared with vector RAG (2 LLM calls, about
  2,900 tokens per question).
- **Caveats:** one benchmark (English news), one model, one host; scores are exact-match labels, not free-form answers.
  - The test-split baseline is dense vector search only; BM25 and hybrid ranking were run on the dev split only
    ([below](#050-hybrid-ranking-development-results-not-held-out)).
  - Benchmark runs use the news-specific planning prompt `decompose-v2`; users get `decompose-docs-v1`, which matched
    it on retrieval for 527 dev questions ([docs/phase4_package_design.md](docs/phase4_package_design.md)).
  - 99% of the answerable test questions (1,567 of 1,578) name a source, so folders without a source field may gain
    less.

Full analysis: [docs/phase7_results.md](docs/phase7_results.md). Other measurements
([docs/real_corpus.md](docs/real_corpus.md)):

- **Real documents (Test 3):** on 487 public documents / 68,906 chunks indexed on one laptop, 28/30 answerable questions
  correct and grounded, 7/7 correctly declined, 2/3 false premises fully corrected (owner-adjudicated).
- **Indexing memory (0.2.1):** peak memory on the same 100-file slice fell from 9,719 MB to 1,741 MB, with a
  byte-identical index. Large folders: [docs/indexing.md](docs/indexing.md).

### 0.5.0: hybrid ranking (development results, not held-out)

0.5.0 adds a keyword (BM25) index and fuses its ranking with the vector ranking (reciprocal rank fusion): profile
`v0.5`, now the default. It was compared on the 767 MultiHop-RAG **dev** questions, one run, same model, host and label
mode. **These are development results, not held-out:** the dev split includes the 527 questions used to choose and
check the design.

| system (dev split, 767 questions, 1 run) | overall | comparison | inference | temporal | null | false refusals |
|---|---|---|---|---|---|---|
| plain vector RAG | 68.7% (65.5–72.0) | 51.0% | 93.1% | 52.0% | 85.6% | 23.2% |
| plain BM25 RAG | 77.7% (74.7–80.6) | 68.5% | 97.6% | 57.1% | 90.0% | 17.1% |
| `ask --profile v0.1` (the 0.4 default) | 84.9% (82.3–87.4) | 81.3% | 93.1% | 77.7% | 86.7% | 3.8% |
| `ask`, 0.5.0 default (v0.5, hybrid) | 87.7% (85.4–90.0), development result | 86.8% | 95.1% | 79.4% | 86.7% | 3.0% |

- **Hybrid `ask` vs v0.1 `ask`: +2.9 points overall** (development result; 47 questions only hybrid right, 25 only
  v0.1; McNemar p = 0.013), **but +3.8 points on the 527 questions used to choose the design (p = 0.009) and +0.8 on
  the other 240 (p = 0.81), so a gain on unseen questions is not established.** The held-out result is still the
  82.2% above, measured with the v0.1 method.
- **The gain is mostly in comparison questions** (+5.4 points); inference +2.0, temporal +1.7, null unchanged; false
  refusals 3.8% → 3.0%.
- **Plain BM25** (77.7%) beats plain vector RAG (68.7%) but is 7.2 points behind `ask` v0.1 (84.9%; p = 6.7e-6): it
  puts as many gold facts into the context, but loses on comparison and temporal questions and refuses more often.
- **Hybrid `ask` vs plain BM25** (development result, added after the results): +10.0 points on all 767 (107
  questions only `ask` right, 30 only BM25), +11.0 on the 527 used to choose the design (79 vs 21), +7.9 on the other
  240 (28 vs 9, p = 0.003).

Full analysis: [docs/v0.5.0_results.md](docs/v0.5.0_results.md).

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
rs.map("map.html")                      # offline page of how the documents connect; no calls
```

## Commands

| command | what it does | cost |
|---|---|---|
| `redstring index <folder>` | chunks and embeds the folder locally; re-runs only process new, changed and deleted files | free, no API calls |
| `redstring ask "<question>"` | answers with `[n]` citations; `--style label` for a short answer | 2 LLM calls, cached |
| `redstring search "<query>"` | passages ranked as `ask` ranks them (hybrid by default); the same results as the MCP `search` tool | free, no API calls |
| `redstring inspect` | index stats, documents, chunks, entities, claims | free |
| `redstring map [folder]` | writes one offline HTML page of how the documents connect: a line joins two documents with similar passages (similar passages, not a proven fact; `ask` and `search` do not use it). The page contains excerpts: share it with care | free, no API calls |
| `redstring extract` | optional, separate from `ask`: extracts claims into the index; asks before spending | tokens |

All flags, and what is and is not in the package: [docs/cli.md](docs/cli.md).

## Limitations

- No OCR: scanned PDFs are skipped. No `.doc` or HTML.
- Keyword ranking is plain BM25 over words (no stemming, no synonyms), fused with the vector ranking; it needs a
  Python whose SQLite has FTS5 (otherwise ranking falls back to vector search and says so).
- Context packing is the weak point: the right document can be found while the answer passage misses the 2,000-token context.
- Evaluated with one model per evaluation and one public benchmark (English news, label mode).
- One local user per index; no server.
- `extract` is not used by `ask`: its claims do not change any answer.

Details and evidence: [docs/limitations.md](docs/limitations.md).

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

## Project status

**Current version: 0.6.0**, on PyPI as `redstring-kg`. Stable: indexing (text, PDF, DOCX), the default `ask` path
(profile `v0.5`: the 0.4 path with hybrid keyword + vector ranking; `--profile v0.1` keeps 0.4's vector ranking),
citations, `search`, `inspect`, and the MCP server (since 0.3.0; graph tools new in 0.4.0, no measured answer benefit
on MultiHop-RAG). New in 0.6.0: `redstring map`, an offline page of how the documents connect. Opt-in:
`--profile v0.2` and `--chunker sentences-v2` (measured, not better enough to be defaults;
[docs/profile_v0.2.md](docs/profile_v0.2.md)).
Removed in 0.5.0: `scope_check`, `conflict_check`, `grade_evidence` (each failed its own acceptance test; the names are ignored with a warning until 0.6.0; code in [research/phase5_checks/](research/phase5_checks/)). `extract` works; `ask`
does not use its claims (the graph tools do).
No further features are planned for this portfolio version ([future scope](docs/limitations.md#future-scope-not-built));
further answer-stage fixes are being evaluated on a separate branch.

**Upgrading from 0.4.x:** the first time 0.5.0 opens an index for writing (`redstring index`, or `redstring mcp
--folder`) it adds the keyword index, once: the index file grows by about 29% (+75.3 MB on a 261.5 MB index, 4.2 s).
**0.4.x cannot open the upgraded index** and suggests deleting it: do not delete it; upgrade every install that uses
the folder (other machines, MCP client configs that run another Python or `uvx`). Details:
[docs/releases/v0.5.0.md](docs/releases/v0.5.0.md).

## Research and development

Built as an AI-engineering project with pre-registered evaluations; failures are recorded in the phase write-ups.
The package grew out of a research project; its phases and results are in `docs/`:

- **Phase 1** baseline: vector search, 68.5% (137/200) on the fixed dev comparison set (200 MultiHop-RAG dev questions)
  ([docs/phase1_baseline.md](docs/phase1_baseline.md)).
- **Phase 2** claim extraction with gpt-oss-120b: Re-DocRED micro F1 0.238 end to end; 4,081 claims from 609 news
  articles for $1.92, 72.5% correct (29 of 40 sampled; [docs/phase2_results.md](docs/phase2_results.md)).
- **Phase 3** retrieval: decomposition + source/date-aware search, 84.0% (168/200); the claim-graph entity index adds no
  answer value on MultiHop-RAG, whose questions span named articles rather than chains of relations, so it was not
  put into `ask` ([docs/phase3_retrieval.md](docs/phase3_retrieval.md)).
- **Phase 4** this package ([docs/phase4_package_design.md](docs/phase4_package_design.md)).
- **Phase 5** answer-quality profile v0.2 and three experimental checks ([docs/phase5_summary.md](docs/phase5_summary.md)).
- **Phase 6** MCP graph tools: no measured answer benefit in a three-way agent test ([docs/phase6_results.md](docs/phase6_results.md)).
- **Phase 7** final evaluation on the held-out test split (1,789 questions): `ask` 82.2% (v0.1 method) vs vector RAG 68.0%,
  closed-book 49.4% ([docs/phase7_results.md](docs/phase7_results.md)).
- **0.5.0** hybrid (BM25 + vector) ranking: `ask` +2.9 points over v0.1 on 767 dev questions (development result,
  mostly comparison questions), but +3.8 points on the 527 questions used to choose the design and +0.8 on the other 240, so a gain on unseen questions is not established; plain BM25 77.7%
  ([docs/v0.5.0_results.md](docs/v0.5.0_results.md)).
- **0.2.1** real-corpus stress test and memory fix ([docs/v0.2.1_design.md](docs/v0.2.1_design.md),
  [docs/technical_case_study.md](docs/technical_case_study.md)).

## Contributing and dev setup

Editable install, tests, CI, datasets and repository layout: [docs/dev.md](docs/dev.md).

## Naming

The name `redstring-kg` comes from the project's start as a claim/knowledge-graph extraction experiment
([Phase 2](docs/phase2_results.md)); the question-answering path that shipped is decomposition plus metadata-aware
hybrid (vector + keyword) retrieval; the knowledge-graph experiments are described under [Research and development](#research-and-development).
A different PyPI project is named `redstring`; installing both in one environment would clash on the
import name.

## License

MIT; see [LICENSE](LICENSE).
