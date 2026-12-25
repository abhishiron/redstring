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
| `redstring map [folder]` | one offline HTML page of how the documents connect ([below](#map-how-the-documents-connect)). `--out FILE` (default `map.html` in the current folder; an existing file is replaced only with `--force`), `--open` | free, no API calls |
| `redstring extract` | optional and **separate from `ask`**: extracts claims (subject, relation, object, with the evidence sentence) into the index. Shows documents, chunks, calls and an approximate cost and asks before spending; `--estimate`, `--yes`, `--schema` (default `news`; see [below](#extract-on-documents-that-are-not-news)), `--workers` | tokens |

Commands other than `index` find the index from the current folder upwards; `--db` points at one explicitly.

The MCP commands (`redstring setup`, `redstring mcp`) are described in [mcp.md](mcp.md).

To see what the model was given and how the question was split:

```bash
redstring ask "What did we decide about the Acme contract?" --show-context -v
redstring ask "What did we decide about the Acme contract?" --json      # citations, sub-queries, usage, latency
redstring inspect                                                       # index stats
```

## `map`: how the documents connect

```bash
redstring map ~/notes --open      # writes map.html here and opens it
```

`redstring map` reads the index only (no API key, no LLM, nothing written to the index) and writes one HTML file that
works offline. Each card is a document; a line joins two documents whose passages are close in the stored embeddings:
pairs of passages where each is among the other's 5 nearest passages in other documents. Each document keeps its 3
strongest links. Click a card to see what it connects to, or a line to read the passages behind it, each with its file
and lines or page; no passage is shown twice, and "…" marks where text was cut.

- **What a line means:** similar passages, not a proven fact. Two documents can share wording without saying the same
  thing. `ask` and `search` do not use the map.
- **One or two documents:** the cards are sections instead (Markdown `#` to `###` headings, Word Title and Heading 1-3
  styles) or pages (PDF). Consecutive pages or sections are never linked, nor are passages next to each other: they
  share words, and the links between distant parts are the useful ones. With one document the page is named after
  it, not its folder.
- **PDF page names:** each page is named by its first numbered heading, such as "11: Relational databases" for
  "2.1 Relational databases". Only headings numbered on two levels or more count (`2.3 Database design`, not a `1.`
  list item), with a capital letter after the number, at most 12 words, no full stop at the end and no page number
  (a contents line), and only when the number comes after the previous heading's. A page without a heading takes the
  last heading before it plus "(continued)"; with fewer than 2 headings in the PDF, pages keep "Page 11". Unnumbered
  headings are not detected, so a page that starts an unnumbered part is named as a continuation.
- The index keeps no headings, so they are read from the files themselves; a file that changed since it was indexed
  gets one card (or page numbers) until you run `redstring index` again.
- **Small folders:** with 3 or more documents but fewer than 200 passages, passages are compared by plain cosine
  similarity with a floor of 0.70. Larger folders are first centred on the mean of all passages, which removes what
  every passage shares, with a floor of 0.45; in a small folder that shared meaning is most of what links documents,
  so centring would leave no links (the four example notes got none). The 200 and 0.70 limits were chosen by looking
  at a few small folders, not measured on a test set. With no link above the floor, the page says "No strong links
  found. These documents may be about different things."
- **Large folders:** similarity is computed a block of passages at a time, so memory grows with the number of passages,
  not with its square. On a copy of the Stage B index (487 documents, 68,906 passages; [indexing.md](indexing.md)) it
  took 57 s on the test laptop, and the process peaked at 419 MB, 289 MB above where it started (the embeddings alone
  are 106 MB); the page was 664 KB. Above 150 documents the page shows the 150 most connected and says so.
- **Privacy:** the page contains excerpts from your documents, so share it with care. Document text is shown as plain
  text, never as HTML, and the page makes no network requests (its content security policy blocks them).

## `extract` on documents that are not news

By default `redstring extract` uses the `news` schema, made for news articles: people, companies, products, deals,
lawsuits, announcements. On study notes, code documentation or other kinds of documents it finds few useful facts, so
give it a schema of your own with `--schema`. A schema is a YAML file with entity types and relations; for each
relation, `subject` and `object` list the entity types allowed on each side. This one is for study notes and
technical docs:

```yaml
name: tech-notes
description: Facts from study notes and technical documentation.
grounding: loose  # one entity in the evidence sentence, the other anywhere in the document
entity_types:
  tool: a named library, framework, language, service, command or file format
  concept: a technique, algorithm, pattern or term
  person: a named human
  org: a company, team, project or standards body
relations:
  uses: {subject: [tool, concept], object: [tool, concept], description: "is built on, calls or requires"}
  part_of: {subject: [tool, concept], object: [tool, concept, org], description: "is a module, feature or kind of"}
  alternative_to: {subject: [tool, concept], object: [tool, concept], description: "can be used instead of"}
  replaced_by: {subject: [tool, concept], object: [tool, concept], description: "is deprecated in favour of"}
  created_by: {subject: [tool, concept], object: [person, org], description: "was made or is maintained by"}
```

Save it as `tech-notes.yaml`, then:

```bash
redstring extract --schema tech-notes.yaml --estimate   # documents, calls and cost; nothing is spent
redstring extract --schema tech-notes.yaml
```

The prompt shows each relation with its type names (`uses (tool|concept>tool|concept)`), not the type descriptions,
so use type names that explain themselves. The rest of the extraction prompt was written and tested for news and
still calls the documents "news articles". What the graph can and cannot do: [limitations.md](limitations.md#known-limitations).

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
