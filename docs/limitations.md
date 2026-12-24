# Known limitations and future scope

This page covers what Redstring does badly or not at all, with the evidence behind each point, and the ideas that
were not built. Back to the [README](../README.md).

## Known limitations

- **Context packing is the weak point.** In 5 of 30 answerable questions the right document was retrieved but the
  passage holding the answer was not packed into the 2,000-token context. Two of these became answer failures:
  **Q014** (the model gave a plausible but wrong "first step") and **Q024** (a table on another page was not packed,
  so the model honestly declined). Long documents (a 23-page report, an 1,800-line design document) were the worst
  cases. (Test 3; see [real_corpus.md](real_corpus.md).)
- **Generation can under-use good evidence.** In **Q037** the correcting passage was cited, yet the answer did not
  state plainly that the question's premise was wrong.
- **Similar documents.** Near-identical notices (for example several Federal Register or legislative notices of one
  type) can fill the context. In Test 3 the model did not use the misleading ones, but the risk grows with corpora full
  of templates, and the source/date priority depends on the decomposer naming the right source: in one case it chose a
  similar but wrong source and the gold document dropped out of the context.
- **Retrieval approach.** Dense vectors from one small English model, fused (0.5.0 default) with plain BM25 keyword
  ranking: no stemming, synonyms or re-ranker. The keyword index stores its own copy of each chunk's text (index about
  29% larger). Hybrid ranking was measured on development questions only: +2.9 points over v0.1, but
  +3.8 points on the 527 questions used to choose the design and +0.8 on the other 240, so a gain on unseen questions is not established ([v0.5.0_results.md](v0.5.0_results.md)). Brute-force search loads all vectors: comfortable up to about 200,000
  chunks.
- **`extract` is not part of `ask`.** Claim/entity extraction is a separate, paid command; its output does not change
  any answer. `ask` and `search` never read the graph; only the MCP graph tools and `redstring inspect` do.
- **`extract` assumes news by default.** Its default schema (`news`) was made for news articles: people, companies,
  products, deals, lawsuits. Other kinds of documents (study notes, technical docs, research papers) need their own
  schema, given with `--schema`; [cli.md](cli.md#extract-on-documents-that-are-not-news) has a working example for
  study notes and technical docs. A custom schema gets its own prompt (its description of the documents and every
  entity type with its description); that prompt is new and has not been measured on any test set. With the built-in
  schemas each line of a PDF is still a separate sentence, so a sentence that wraps is cut in two (custom schemas join
  it).
- **The graph can be patchy and literal.** Extraction keeps only facts that fit a relation in the schema, so a document
  can yield few facts or none, and coverage varies between documents. Names are merged only when they differ in case,
  punctuation or a leading "The", or when a document defines a short form as "Long name (ABC)" or "ABC (Long name)"
  (then "ABC" and "Long name" are one entity, named "Long name (ABC)"): "Express" and "Express.js" stay two entities, as
  do "Postgres" and "PostgreSQL". Every fact points to a real source line, but the fact itself can still be wrong or too
  literal: the model can pick the wrong relation or direction, or turn a passing remark into a fact. Check the evidence
  sentence.
- **Evaluation.** Small question sets; one model per evaluation; the MultiHop-RAG number is for the short `label`
  style, not free-form answers; Test 3 verdicts are partly manual.
- **Inputs.** No OCR (scanned PDFs are skipped), no `.doc`, no HTML; tables and multi-column PDFs lose layout. Dates
  come only from metadata, front matter or the file name (see [metadata.md](metadata.md)).
- **Operation.** One local user per index; no server; an interrupted index run re-embeds its unfinished group.

## Future scope (not built)

- **Context packing:** select passages within a long document by more than rank order (the main Test 3 failure).
- **Streaming ingest:** extract and embed file by file instead of holding every new chunk's text until embedding.
- **Resumable indexing:** checkpoints within a run, so an interrupted group need not be embedded again.
- **Query-time memory:** search loads the full vector matrix; very large indexes would need a memory-mapped or
  approximate index.
