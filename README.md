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

On your own folder of notes, PDFs or Word files:

```bash
pip install redstring-kg                 # add [pdf], [docx] or [pdf,docx] for those file types
export GROQ_API_KEY=...                  # or WANDB_API_KEY + WANDB_PROJECT, OPENROUTER_API_KEY, or REDSTRING_BASE_URL
redstring index ~/Documents/notes        # your folder; local, no API calls; the embedding model downloads once
cd ~/Documents/notes
redstring ask "What did we decide about the vendor contract?"
```

**Try it on the sample notes.** The four example files are in this repository, not in the pip package:

```bash
git clone https://github.com/abhishiron/redstring
cd redstring
redstring index examples/notes
cd examples/notes
redstring ask "What did we decide about the Acme contract, and did Acme owe us anything later?"
```

Set **one** provider key; Redstring reads keys from environment variables only ([docs/providers.md](docs/providers.md)).
Loading keys from a `.env` file, including on PowerShell: [docs/dev.md](docs/dev.md). PDF and DOCX:
[docs/pdf_docx.md](docs/pdf_docx.md). Dates, sources and titles: [docs/metadata.md](docs/metadata.md).

## Use with Claude Desktop, Cursor or Claude Code

```bash
pipx install "redstring-kg[mcp,pdf,docx]"       # or: pip install "redstring-kg[mcp]" in a venv
redstring setup claude-desktop ~/notes          # or: cursor, claude-code
```

Then restart the client (Claude Desktop: quit it completely and start it again). The server indexes the folder in the
background on first start and answers from what is indexed so far.

| tool | what it does | cost |
|---|---|---|
| `search` | passages ranked by similarity, with title, source, date, line range and score | free: local, no LLM call |
| `get_document` | the text of one indexed document, by lines (line numbers match citations) | free: local, no LLM call |
| `ask` | `redstring ask` with the default profile: answer with `[n]` citations | 2 LLM calls on your key |

Graph tools (`resolve_entity`, `facts_about`, `path_between`) appear on indexes built with `redstring extract`.
Cursor: not yet tried in Cursor. Everything else (what `setup` changes, manual config, log folders, uvx, read-only
behaviour, untrusted content, graph tools): [docs/mcp.md](docs/mcp.md).

## How it works

```
question
  → decompose   (1 LLM call: 1–3 sub-queries, each with the sources and dates the question names)
  → retrieve    (per sub-query: cosine ranking over all chunks, chunks from matching sources/dates first)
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
mean of the four type accuracies.

| system | overall | type average | comparison | inference | temporal | null | false refusals | $ / question |
|---|---|---|---|---|---|---|---|---|
| closed-book (no documents) | 49.4% (47.3–51.5) | 48.3% (46.1–50.5) | 29.7% | 79.2% | 38.6% | 45.8% | 34.6% | $0.00007 |
| plain vector RAG (2,000 tokens) | 68.0% (65.9–70.1) | 69.6% (67.6–71.6) | 48.5% | 91.9% | 55.7% | 82.5% | 21.1% | $0.00035 |
| **Redstring `ask` (v0.1 default)** | **82.2% (80.5–83.8)** | **81.8% (80.1–83.5)** | **77.1%** | **93.1%** | **73.9%** | **83.3%** | **3.5%** | $0.00056 |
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
  - The baseline is dense vector search only; no BM25 or hybrid baseline has been run.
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

## Commands

| command | what it does | cost |
|---|---|---|
| `redstring index <folder>` | chunks and embeds the folder locally; re-runs only process new, changed and deleted files | free, no API calls |
| `redstring ask "<question>"` | answers with `[n]` citations; `--style label` for a short answer | 2 LLM calls, cached |
| `redstring inspect` | index stats, documents, chunks, entities, claims | free |
| `redstring extract` | optional, separate from `ask`: extracts claims into the index; asks before spending | tokens |

All flags, and what is and is not in the package: [docs/cli.md](docs/cli.md).

## Limitations

- No OCR: scanned PDFs are skipped. No `.doc` or HTML.
- No lexical or hybrid search: exact codes and rare identifiers depend on the embedding.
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

**Current version: 0.4.1** (2026-12-24), on PyPI as `redstring-kg`. Stable: indexing (text, PDF, DOCX), the default
`ask` path (profile `v0.1`), citations, `inspect`, and the MCP server (since 0.3.0; graph tools new in 0.4.0, no
measured answer benefit on MultiHop-RAG). Opt-in: `--profile v0.2` and `--chunker sentences-v2` (measured, not better enough to be defaults;
[docs/profile_v0.2.md](docs/profile_v0.2.md)).
Removed in 0.5.0: `scope_check`, `conflict_check`, `grade_evidence` (each failed its own acceptance test; the names are ignored with a warning until 0.6.0; code in [research/phase5_checks/](research/phase5_checks/)). `extract` works; `ask`
does not use its claims (the graph tools do).
No further features are planned for this portfolio version ([future scope](docs/limitations.md#future-scope-not-built));
further answer-stage fixes are being evaluated on a separate branch.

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
- **Phase 7** final evaluation on the held-out test split (1,789 questions): `ask` 82.2% vs vector RAG 68.0%,
  closed-book 49.4% ([docs/phase7_results.md](docs/phase7_results.md)).
- **0.2.1** real-corpus stress test and memory fix ([docs/v0.2.1_design.md](docs/v0.2.1_design.md),
  [docs/technical_case_study.md](docs/technical_case_study.md)).

## Contributing and dev setup

Editable install, tests, CI, datasets and repository layout: [docs/dev.md](docs/dev.md).

## Naming

The name `redstring-kg` comes from the project's start as a claim/knowledge-graph extraction experiment
([Phase 2](docs/phase2_results.md)); the question-answering path that shipped is decomposition plus metadata-aware
vector retrieval; the knowledge-graph experiments are described under [Research and development](#research-and-development).
A different PyPI project is named `redstring`; installing both in one environment would clash on the
import name.

## License

MIT; see [LICENSE](LICENSE).
