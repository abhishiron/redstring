# Custom-schema extraction fixes (branch `extract-custom-schemas`)

This page records the `redstring extract` fixes for custom schemas (from user feedback, 24 Dec) and the
before-and-after test that decides whether they are kept. Back to the [README](../README.md).

## What changed

For a schema the user writes (any schema not loaded from `redstring/schemas/`):

- The prompt describes the documents with the schema's `description` instead of "news articles", lists every entity
  type with its description, and allows only those types.
- In PDFs, a line that wraps inside a sentence is joined to the next (the newline becomes a space, so offsets do not
  move). Headings, list items, table rows and code are not joined. A line that only starts with `from`, `return`,
  `let`, `class`, `public` or `private`, or names a call such as `fetch()`, is code only if it also has a code mark
  (`;` at the end, `=`, brackets, a call with arguments at the end, `from x import`).
- "Let's Encrypt" keeps its "'s"; Unicode hyphens match "-".

For every schema: a short form defined in a document as "Long name (ABC)" or "ABC (Long name)" becomes one entity with
the long name, using only that document's own definition; `redstring extract` lists rejected claims by reason.

The built-in schemas (`news`, `redocred`) are unchanged: their prompts are byte-identical (sha256 test in
`tests/test_extract_custom.py`), and a cache-only replay of the Phase 2 news run gives the same 4,081 claims and
rejections in all 1,563 packs. Hyphen and contraction matching for them is backlog item 26, not done.

## Before-and-after test (written 2026-12-24, before any paid call)

- **Input:** one PDF, the owner's Web Development II study notes. It is not in the repository, and no text from it is
  committed; the indexes, the rating sheet and its answer key are kept outside the repository.
- **Schema:** the `tech-notes` study schema from [cli.md](cli.md#extract-on-documents-that-are-not-news), the same
  file for both runs.
- **Runs:** before = `main` at `ee3029c`; after = this branch (extraction code as of `267029d`). Same provider, model
  and settings for both: the `custom` provider on the Hugging Face router, `openai/gpt-oss-120b:amazon-bedrock`, the
  package's extraction parameters (temperature 0, reasoning effort medium, at most 6,000 completion tokens), one
  worker. Each run gets a fresh index and a fresh cache.
- **Budget:** $0.10 in total across both runs, counted at $0.20 / $0.80 per million input / output tokens (a third
  above the $0.15 / $0.60 list price, as in Phase 7). Before each call, the run stops if the counted spend plus that
  call's worst case (its prompt plus 6,000 completion tokens) would pass the cap.
- **Measured for each run:**
  - facts kept, and rejections by reason;
  - topics: distinct entities in the kept facts;
  - separate pieces: connected groups of entities, linked by kept facts; biggest piece: the entities (and facts) in
    the largest one;
  - quotes cut mid-sentence: a kept fact's quote that starts with a lowercase letter, or that is followed in the PDF
    text (after spaces and line breaks) by a lowercase letter;
  - actual cost, from the reported tokens at the list price.
- **Rating:** 20 kept facts drawn at random from each run (seed 20261224; all of them if a run keeps fewer than 20),
  shuffled into one sheet of 40 that does not say which run a fact came from. Each row shows the fact, its quote and
  the lines around it; the owner rates it correct, wrong or unclear. The answer key is a separate file. Claude does
  not rate the facts, and no code changes after the results are seen.
- **Pass rule:** the after run must keep more facts than the before run, **and** its share of wrong facts must not be
  higher. Share of wrong facts = facts rated wrong ÷ facts rated for that run (unclear counts as rated, not as wrong).
- **Limits:** one PDF and 20 rated facts per run make this a coarse check, not a significance test.

## Results (added 2026-12-24, after the owner rated the sheet)

**Result: FAILED against its pass rule.** More facts kept: met (91 against 81). Share of wrong facts not higher:
not met (2 of 20 against 1 of 20).

Counts only. The facts, quotes, indexes, rating sheet and answer key stay outside the repository.

| | before (`main` ee3029c) | after (this branch, 3941a95) |
|---|---|---|
| Facts kept | 81 | 91 |
| Rejected | 5 | 7 |
| Topics | 107 | 114 |
| Separate pieces | 30 | 24 |
| Biggest piece: entities / facts | 16 / 19 | 43 / 42 |
| Quotes cut mid-sentence | 31 | 19 |
| Calls / failed packs | 16 / 0 | 16 / 0 |
| Tokens in / out | 29,241 / 29,340 | 28,797 / 35,875 |
| Cost at list price | $0.0220 | $0.0258 |
| Rated correct / wrong / unclear (of 20) | 18 / 1 / 1 | 18 / 2 / 0 |
| Share of wrong facts | 1 / 20 | 2 / 20 |

- Rejections by reason, before: `type_not_allowed:subject:org` 1, `type_not_allowed:object:org` 1,
  `object_not_in_document` 1, `no_entity_in_evidence` 1, `same_entity` 1.
- Rejections by reason, after: `same_entity` 2, `type_not_allowed:object:tool` 2, `evidence_too_long` 2,
  `object_not_in_document` 1.
- Total: $0.0478 at list price, $0.0638 counted against the $0.10 cap; neither run was stopped.

## Second before-and-after test (written 2026-12-25, before any paid call)

This is the last round. If this test fails, the new custom-schema behaviour is not merged.

- **Changes since the first test** (commit `bf8eee9`): "ABC (Long name)" is joined like "Long name (ABC)"; prose lines
  that start with `from`, `return`, `let`, `class`, `public` or `private`, or name a call such as `fetch()`, are no
  longer taken for code; the docs example schema has `is_a` and `owned_by`, with `part_of` and `created_by` narrowed.
- **Input:** the same PDF as the first test (sha256 `605e99b91562064e...`), not in the repository.
- **Schema:** a study schema written by another user (`study-schema.yaml`, sha256 `1f60fd1d3252375f...`; 3 entity
  types, 8 relations), the same file for both runs. It is not in the repository.
- **Runs:** before = `main` at `ee3029c`; after = this branch with the extraction code as of `bf8eee9`. Provider,
  model, settings and budget as in the first test: the `custom` provider on the Hugging Face router,
  `openai/gpt-oss-120b:amazon-bedrock`, the package's extraction parameters, one worker, a fresh index and a fresh
  cache for each run, $0.10 in total across both runs, counted and stopped as in the first test.
- **Measured for each run:** as in the first test, plus rejections for unknown types: rejected claims whose reason
  starts with `unknown_type:` (an entity type that is not in the schema).
- **Rating:** 40 kept facts drawn at random from each run (seed 20261225; all of them if a run keeps fewer than 40). A
  fact drawn for both runs (the same relation, and the same subject and object names after `retrieval.norm`) is shown
  once, with the quote of one of the two picked at random with the same seed, and its rating counts for both runs.
  The rows are shuffled, the sheet does not say which run a fact came from, and the answer key is a separate file.
  The owner rates each fact correct, wrong or unclear. Claude does not rate the facts, and no code changes after the
  results are seen.
- **Pass rule:** the test passes only if all three hold:
  1. rejections for unknown types fall by at least half: after <= before / 2 (so if the before run has none, the
     after run must have none);
  2. the after run keeps more facts than the before run;
  3. the after run's share of wrong facts is at most 10 percentage points higher than the before run's. Share of
     wrong facts = facts rated wrong / facts rated for that run (unclear counts as rated, not as wrong).
- **Limits:** one PDF and 40 rated facts per run; a coarse check, not a significance test.

**Status (2026-12-25): paused, not run.** (One call made before the Hugging Face key failed; output not looked at.)
