# Redstring architecture (0.5.0)

This page describes what the code in `src/redstring/` does today. Two paths share one SQLite index: **index** (local,
no API calls) and **ask** (two LLM calls). A third, optional path, **extract**, writes claims and entities into the
same index; `ask` does not read them.

## Data flow

```mermaid
flowchart TD
    subgraph INDEX["redstring index folder — local, no API calls"]
        F["Folder: .md .markdown .txt<br/>.pdf .docx (optional extras)<br/>.redstringignore respected"]
        L["Read and clean text<br/>ingest.py, loaders.py<br/>PDF text layer via pypdf; DOCX via python-docx<br/>ligatures, repeated headers/footers, hyphenation"]
        M["Metadata per file: title, source, date<br/>metadata.jsonl → front matter → file name"]
        C["Chunk<br/>words-v1: 100 words, 20 overlap (default)<br/>char, line and PDF page positions"]
        E["Embed locally<br/>fastembed ONNX, BAAI/bge-small-en-v1.5, 384-d<br/>source and title + chunk text, 32 texts per call"]
        S[("SQLite index<br/>.redstring/redstring.db<br/>documents, chunks, float32 vectors,<br/>FTS5 keyword index of chunk text")]
        F --> L --> M --> C --> E --> S
    end

    subgraph ASK["redstring ask — 2 LLM calls, replies cached"]
        Q["Question"]
        D["Decompose: LLM call 1<br/>decompose.py<br/>1–3 sub-queries, each with the sources and dates<br/>the question names (corpus source list in the prompt if ≤ 50)"]
        R["Rank per sub-query: retrieval.py, ask.Searcher<br/>brute-force cosine over all chunk vectors,<br/>fused with BM25 keyword ranking (default v0.5);<br/>chunks from matching sources / date windows first,<br/>then the rest in fused order"]
        P["Pack context: answer.py, ask.answer_pack<br/>2,000-token budget split evenly across sub-queries,<br/>filled from the whole question's ranking;<br/>whole chunks in rank order, numbered [1]..[n]"]
        A["Answer: LLM call 2<br/>'use only the numbered passages, cite each statement,<br/>say the documents do not answer if they do not'"]
        O["Cited answer<br/>[n] → path:lines or path p. N,<br/>title, source, date"]
        Q --> D --> R --> P --> A --> O
    end

    S -- "chunks + vectors loaded; keyword index read live" --> R
    LLM(["OpenAI-compatible endpoint<br/>W&B, Groq, OpenRouter or custom<br/>llm.py: one provider per run, reply cache"])
    D -. "call" .-> LLM
    A -. "call" .-> LLM

    subgraph EXTRACT["redstring extract — optional, separate, costs tokens"]
        X["Claim extraction per chunk pack<br/>extract.py, extract_folder.py<br/>cost estimate shown first"]
        G[("claims and entities tables<br/>same SQLite file<br/>NOT read by ask")]
        I["redstring inspect entities / claims"]
        X --> G --> I
    end

    S --> X
    X -. "call" .-> LLM
```

## Components

| Step | Module | What it does | Notes |
|---|---|---|---|
| Scan | `ingest.scan` | Lists supported files under the folder, skipping dot-files and `.redstringignore` matches | Re-runs compare fingerprints: only new, changed and deleted files are processed |
| Extract text | `ingest.file_text`, `loaders.py` | UTF-8 text files as is; PDF per page with page labels; DOCX paragraphs and table rows | Scanned PDFs (no text layer) and encrypted PDFs are skipped with a reason; no OCR |
| Clean | `loaders.clean_pages`, `loaders.no_surrogates` | Ligatures, repeated PDF headers/footers, contents dot leaders, end-of-line hyphenation, lone surrogates → U+FFFD | PDF/DOCX only; text files are not altered |
| Metadata | `ingest.resolve_metadata` | Title, source and date from `metadata.jsonl`, then front matter, then the file name | File modification time is never used as a date |
| Chunk | `vector.windows`, `segment.py` | `words-v1`: 100-word windows, 20-word overlap, with character/line/page offsets. `sentences-v2` (opt-in) keeps sentences, list items and table rows whole | The chunker is fixed per index |
| Embed | `vector.embed_passages` | fastembed ONNX, `BAAI/bge-small-en-v1.5`, L2-normalised float32; the embedded text is `source \| title` plus the chunk | Default 32 texts per call (0.2.1; was 256). Groups of up to 2,048 chunks are embedded and committed per transaction; a failing group is retried per document |
| Store | `store.py` | One SQLite file: documents, chunks with vectors, and (after `extract`) entities and claims | Index schema 3 (0.5.0): adds `chunks_fts`, an FTS5 keyword index of the chunk text, built once from the stored chunks on the first writable open of a schema-2 index; `.redstring/` has its own `.gitignore` |
| Decompose | `decompose.py` | LLM call returning up to 3 sub-queries with `sources` and `dates`; the prompt names the corpus's sources (if ≤ 50) and date range and forbids guessing answers | Unparseable reply: falls back to the whole question, with any sources it names and no date filter |
| Rank | `retrieval.meta_rank`, `ask.Searcher` | For each sub-query: cosine similarity against every chunk and, in the default profile `v0.5`, BM25 over `chunks_fts`, fused by reciprocal rank fusion (`retrieval.fuse`, k = 60, top 200 of each); chunks whose source and date window match come first | A priority ordering, not a hard filter: if nothing matches, plain fused order. `v0.1` is vector only. No FTS5, or a schema-2 index opened read-only: vector order with a note |
| Merge and pack | `retrieval.merged_ranking`, `ask.answer_pack` | Each sub-query's ranking fills `budget / n` tokens, skipping chunks already taken; the question's own vector order fills the rest; the top 60 are packed whole, in rank order, until the 2,000-token budget is reached | The main measured weakness: in long documents the passage with the answer may be ranked below other chunks of the same document and miss the budget |
| Answer | `ask.ask`, `llm.complete` | Numbered passages (path, lines, source, date, title, text) and the question; temperature 0, `reasoning_effort` low | Prompt `answer-cited-v1` in the default profile |
| Citations | `ask.cited_numbers`, `ask.Citation` | `[n]` (and gpt-oss's `【n】` markers) mapped to the n-th passage's path, line range, PDF pages, title, source and date | Numbers outside the context are reported as invalid |

## Optional layers on the ask path

Off in the default profile (`v0.5`, which is `v0.1` plus hybrid ranking); `--profile v0.2` turns on the first group. They run inside `ask` and are
described in [phase5_design.md](phase5_design.md).

- **v0.2 profile:** decomposition prompt with a "latest" flag and a small recency boost; context ordered by document
  with adjacent chunks merged; stricter answer prompt (status, dates, numbers); evidence-first reply; a computed date
  note; a local word-level citation check (`verify.py`) that can move a citation; one re-ask when an answer has no
  citation.
- **`--verify`:** one extra LLM call to check sentences the word-level check cannot judge.
- **Removed in 0.5.0:** `scope_check`, `conflict_check`, `grade_evidence`. Each failed its own acceptance test
  ([CHANGELOG.md](../CHANGELOG.md)); the code and tests are in `research/phase5_checks/`. The setting names are
  accepted, ignored and warned about in 0.5.x, and unknown from 0.6.0.

## MCP server (unreleased, Phase 6 Step A)

`redstring mcp` (`mcp_server.py`, optional `[mcp]` extra) exposes `tools.py` over stdio: `search` (local vector
ranking with an optional source/date priority, the same `meta_rank` as `ask`), `get_document` (indexed documents
only, by line) and `ask` (the default `ask` path). The index is opened read-only (`Store(read_only=True)`, SQLite
`query_only`). With `--folder`, `indexer.py` runs the normal `Redstring.index` in a background thread (its own
connection; one writer per index across processes via an OS lock on `.redstring/redstring.db.lock`); the tools reload
when the change marker (document count, `meta.last_indexed_at`) moves. `redstring setup` (`setup_client.py`) writes
the client config. Design: [phase6_design.md](phase6_design.md) (Step A, A.2).

## What is not in the architecture

- No re-ranker, no approximate-nearest-neighbour index, no stemming in the keyword index.
- No knowledge-graph traversal at question time. The claims/entities from `extract` are stored and listable, but no
  code on the ask path reads them. A claim-graph entity index was tried in research (Phase 3) and added no answer
  value on MultiHop-RAG ([phase3_retrieval.md](phase3_retrieval.md)).
- No HTTP server, background worker, external vector database or hosted service. Everything is a local SQLite file plus
  calls to the LLM endpoint you configure.
