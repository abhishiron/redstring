# Commands and what the package contains

This page covers every `redstring` command with its flags, and what is and is not in the package. Back to the
[README](../README.md).

## Commands

| command | what it does | cost |
|---|---|---|
| `redstring index <folder>` | reads `.md` / `.markdown` / `.txt` files (PDF / DOCX with the extras), chunks them and embeds them locally (fastembed, `BAAI/bge-small-en-v1.5`); re-running only processes new, changed and deleted files. `--embed-batch-size N` (default 32), `--chunker {words-v1,sentences-v2}`, `--db`, `--quiet` | free, no API calls (the embedding model downloads once) |
| `redstring ask "<question>"` | splits the question into 1–3 searches, retrieves passages, answers with `[n]` citations. `--style label` gives a short answer (Yes / No / a name); `--json`, `--show-context`, `-v`, `--budget`, `--profile`, `--provider`, `--model` | 2 LLM calls, cached |
| `redstring search "<query>"` | passages for a query, ranked as `ask` ranks them, without an LLM call: the MCP `search` tool's own code. `--k N` (default 10), `--json`, `--profile`, `--db` | free, no API calls |
| `redstring inspect` | stats; `inspect docs`, `inspect chunks <file>`, `inspect entities`, `inspect claims [<file>]` | free |
| `redstring extract` | optional and **separate from `ask`**: extracts claims (subject, relation, object, with the evidence sentence) into the index. Shows documents, chunks, calls and an approximate cost and asks before spending; `--estimate`, `--yes` | tokens |

Commands other than `index` find the index from the current folder upwards; `--db` points at one explicitly.

The MCP commands (`redstring setup`, `redstring mcp`) are described in [mcp.md](mcp.md).

To see what the model was given and how the question was split:

```bash
redstring ask "What did we decide about the Acme contract?" --show-context -v
redstring ask "What did we decide about the Acme contract?" --json      # citations, sub-queries, usage, latency
redstring inspect                                                       # index stats
```

## What is and is not in the package

- **Ingestion:** Markdown, TXT (UTF-8); PDF (text layer only, `pypdf`) and DOCX (`python-docx`) as optional extras.
  Per-file isolation: a file that cannot be read or embedded is skipped with a reason, the run continues.
- **Chunking:** 100-word windows with 20 words of overlap (`words-v1`, the default), each with character, line and
  (for PDFs) page positions. `sentences-v2` is an opt-in alternative.
- **Embeddings:** local ONNX model via fastembed, `BAAI/bge-small-en-v1.5` (384 dimensions), stored as float32 in one
  SQLite file; search is brute-force cosine similarity over all chunk vectors.
- **Keyword search (0.5.0):** an SQLite FTS5 index of the chunk text (`unicode61`, no stemming) in the same file,
  ranked by BM25. Any word of the query matches; codes such as `4.2.1` are matched as phrases.
- **Hybrid ranking (default profile `v0.5`, 0.5.0):** the vector and BM25 rankings are fused by reciprocal rank fusion
  (k = 60, top 200 of each). `--profile v0.1` ranks by vector similarity only, as 0.4 did. Without FTS5 in the
  Python's SQLite, or on an old index opened read-only, ranking falls back to vector order with a note.
- **Metadata-aware retrieval:** each file gets a title, source and date (from `metadata.jsonl`, front matter or the
  file name). Chunks whose source and date match what the decomposed question names are ranked first; the rest
  follow in ranking order. This is a priority ordering, not a hard filter.
- **LLM-assisted query decomposition:** one call returns 1–3 sub-queries with the sources and dates the question
  names.
- **Evidence-grounded answering:** the answer prompt allows only the numbered passages, asks for a citation after each
  statement, and tells the model to say "The documents do not answer this." when they do not.
- **Citations:** `[n]` markers map to file and line range; PDF citations give page numbers (the PDF's own page labels
  when it has them).
- **Not implemented:** re-ranking models, OCR, an approximate-nearest-neighbour
  index, an HTTP server or API, and knowledge-graph retrieval. (A read-only MCP server over stdio ships from 0.3.0;
  see [mcp.md](mcp.md).) The claims and entities written by `extract` are stored, can be listed with `inspect` and
  are served by the MCP graph tools, but **`ask` does not read them**.
