# Changelog

## 0.6.0 (2026-12-25)

See `docs/releases/v0.6.0.md`. New command: `redstring map`. Ranking, prompts, profiles, answers and the index format
are unchanged; the frozen 200 cache-only replay gives 84.0% with labels identical to the reference.

- **Removed:** the setting names `scope_check`, `conflict_check` and `grade_evidence` (their checks were removed in
  0.5.0) now give the normal unknown-setting error, as announced; in 0.5.x they were ignored with a warning.

- `redstring map [folder] [--out map.html] [--open] [--force]` writes one offline HTML page of how the indexed
  documents connect, from the stored embeddings only (no API key, no LLM, no network). A line joins two documents
  whose passages are among each other's 5 nearest; each document keeps its 3 strongest links, and clicking one shows
  both passages with file and line or page. With one or two documents the cards are sections (Markdown and Word
  headings) or PDF pages. Above 150 documents the 150 most connected are shown. A line means similar passages, not a
  proven fact, and `ask` and `search` do not use it; the page contains excerpts, so share it with care. Backlog 25.
- Small folders (3 or more documents, fewer than 200 passages) are compared by plain cosine similarity with a floor of
  0.70, without centring: centring removed the meaning such folders share, and the four example notes got no links.
  Larger folders are unchanged (on Stage B: the same cards, links and excerpts). Both limits were chosen on a few small folders,
  not measured on a test set.
- With no links, the page hides "Strongest links" and the slider and says "No strong links found. These documents may
  be about different things."
- With one or two documents, consecutive pages or sections are never linked; the distant links are the useful ones.
- PDF page cards are named by their first numbered heading, such as "11: Relational databases" ("2.1 Relational
  databases"); a page without one takes the last heading before it plus "(continued)"; with fewer than 2 headings,
  "Page 11". `1.` list items, contents lines and out-of-order numbers are not headings.
- With one document the page is named after it (its title or file name), not its folder.
- An opened link shows no passage twice: of its closest pairs, those with passages not already shown.
- "…" only where text was cut (by the excerpt, or because the document goes on before or after the passage).
- README shows the map of the example notes.

## 0.5.1 (2026-12-24)

See `docs/releases/v0.5.1.md`. First-run fixes from user feedback. Ranking, prompts, profiles, answers and the index
format are unchanged; the frozen 200 cache-only replay gives 84.0% with labels identical to the reference.

- README and site show how to set a key in both macOS / Linux (`export GROQ_API_KEY=your-key`) and Windows PowerShell
  (`$env:GROQ_API_KEY = "your-key"`), each with its own copy button on the site, and say it lasts only until the
  window is closed. docs/providers.md adds how to keep it (`setx`, then a new terminal). The PDF/Word install line is
  quoted, so it also works in PowerShell.
- "No LLM provider configured" starts with a one-line example for your shell (PowerShell on Windows, `export`
  elsewhere), then lists the variables, and says that `redstring search` needs no key.
- "No Redstring index here" looks for an index in subfolders (up to 3 levels down; skips hidden folders, `node_modules`
  and virtual environments; never follows links; stops after 2,000 folders) and prints the `cd` command, or lists up
  to 3 when there are several.
- `~` is expanded in every folder and `--db` path and in `REDSTRING_DB` (Windows PowerShell passes it through as typed).
- `redstring search --k` outside 1-50 is a usage error naming the range; `--help` states it (backlog 22).
- `redstring search ... | head` exits without a traceback, also on Windows (backlog 21).
- The MCP server reports Redstring's version in `initialize`, not the `mcp` library's (backlog 20).

## 0.5.0 (2026-12-24)

See `docs/releases/v0.5.0.md`. Hybrid ranking: a keyword (BM25) index next to the vectors, fused with the vector
ranking, is the new default (profile `v0.5`). Design: [docs/v0.5.0_design.md](docs/v0.5.0_design.md); results:
[docs/v0.5.0_results.md](docs/v0.5.0_results.md).

- **Default profile `v0.5`** = `v0.1` plus hybrid ranking: in every sub-query ranking, the fill and the no-plan path,
  the vector order and the BM25 order are fused by reciprocal rank fusion (k = 60, top 200 of each; fixed before any
  run, never tuned). `--profile v0.1` reproduces 0.4.1 (golden test byte-identical; frozen 200 cache-only 84.0%).
- **Results (development, not held-out):** on the 767 MultiHop-RAG dev questions, `ask` with v0.5 was +2.9 points
  ahead of v0.1 (McNemar p = 0.013), but +3.8 points on the 527 questions used to choose the design and +0.8 on the
  other 240 (p = 0.81), so a gain on unseen questions is not established. The gain is mostly in comparison questions
  (+5.4 points); null accuracy unchanged, false refusals 3.8% → 3.0%. Plain BM25 RAG 77.7%, plain vector RAG 68.7%.
  The held-out result stays 82.2%, measured with the v0.1 method; v0.5 has not been run on the test split.
- **Index schema 3:** `chunks_fts`, an SQLite FTS5 index (`unicode61 remove_diacritics 2`) of the embedded text, kept
  in step on every write. A schema-2 (0.4.x) index is upgraded on the first writable open: about +29% in size
  (+75.3 MB on a 261.5 MB index, 4.2 s). **0.4.x cannot open an upgraded index**: upgrade every install that uses the
  folder; do not delete the index.
- A read-only open of a 0.4.x index, or a Python whose SQLite has no FTS5, ranks by vector only and says so in a note.
  Without FTS5, indexes stay at schema 2 and a schema-3 index refuses writes.
- **`redstring search "<query>"`** (`--k`, `--json`, `--profile`, `--db`): passages without an LLM call, from the MCP
  `search` tool's own code. `redstring mcp --profile`.
- **MCP `search`** follows the server's profile (hybrid by default); `score` stays cosine similarity, new
  `keyword_rank`; results are ordered by rank, not score.
- Fix: a keyword hit on a chunk indexed after the in-memory snapshot was loaded raised `KeyError` during ranking; it
  is now skipped until the snapshot reloads.
- **Removed:** `scope_check`, `conflict_check` and `grade_evidence` (each failed its own acceptance test in Phase 5
  Part 2), and the `scope`, `scope_violations`, `conflicts` and `evidence_grade` fields of `Answer`. The setting
  names still parse and are ignored with a `FutureWarning` until 0.6.0. Code and tests moved to
  `research/phase5_checks/`.
- Not in 0.5.0: matching a document by its title or file name (backlog item 17).

## 0.4.1 (2026-12-24)

See `docs/releases/v0.4.1.md`. Patch release: documentation and error messages. Retrieval, prompts, answers and index schema unchanged; golden test
byte-identical.

- `redstring index <folder>` with a missing folder stops with "Folder not found: <path>" before printing or creating
  anything (it printed the bare path after an "Indexing ..." line). `Redstring.index()` raises the same message.
- README quick start works after `pip install` alone: it indexes your own folder; the sample notes are a separate step
  that starts with `git clone` (the folder is in the repository, not the package). Same fix on the site.
- Corrected claim (README, docs, site): passages are ranked first when their source or date matches the question;
  titles and file names are not matched.
- README results caveats: vector-only baseline (no BM25 / hybrid run), benchmark prompt `decompose-v2` vs the users'
  `decompose-docs-v1`, and 99% of answerable test questions naming a source.
- Packaging: `[project.urls]` (Homepage https://redstring.quest, Source, Documentation, Changelog, Issues), a
  description of what the tool does, and the PyPI description built from README.md with relative links made absolute
  (`hatch-fancy-pypi-readme`, build time only), so docs/ and LICENSE links work on PyPI.

## 0.4.0 (2026-12-20)

See `docs/releases/v0.4.0.md`. Phase 6 Steps B and C ([docs/phase6_design.md](docs/phase6_design.md), "Step B as
built"; [docs/phase6_results.md](docs/phase6_results.md)). Ask path, profiles and index schema unchanged; golden test
passes; frozen 200 reproduces cache-only (v0.1 84.0%, v0.2 85.0%).

- MCP graph tools on indexes built with `redstring extract`: `resolve_entity` (names only, no aliases), `facts_about`
  (claims with evidence span, line range as in `get_document`, status, coverage) and `path_between` (asserted claims,
  1-3 hops, no date/money/quantity intermediates, 100,000-edge cap). Read-only, free, strict schemas, pagination.
- Per-claim `confidence`: `high` / `medium` / `low` from grounding distance and supporting documents; uncalibrated,
  not a probability, and every result says so.
- Registered when the index has claims at server start, or always with `redstring mcp --graph-tools`; after
  `redstring extract`, restart the server for them to appear.
- `path_between` chains claims: a path is a sequence of separately extracted claims, not a relation stated between
  its two ends.
- Phase 6 Step C ([docs/phase6_results.md](docs/phase6_results.md)): three-way agent test on the frozen 200 (no tools
  52.0%, search 68.0%, search + graph tools 71.5%, p = 0.32); decision "otherwise": graph tools ship as exploration
  tools, no measured answer benefit on MultiHop-RAG. The agent never called a graph tool on the frozen 200.
- `search` description: `source` is a publisher name as passages show it, not a category such as "news" (agents
  sent `source="news"` 336 times in the first tuning run).
- `llm.complete`: with `tools` in the parameters, tool calls are returned and cached; other calls keep their cache
  keys (golden test, frozen 200 cache-only 84.0% / 85.0%).
- `extract_folder.insert_claim`: the one claim INSERT, shared by `extract` and `research/phase6_load_claims.py`
  (imports the 4,081 Phase 2 claims into a copy of the MultiHop index, `data/phase6/multihop_claims.db`).

## 0.3.0 (2026-12-19)

See `docs/releases/v0.3.0.md`. Phase 6 Step A ([docs/phase6_design.md](docs/phase6_design.md)). Core install, ask
path and index schema unchanged; v0.1 answers byte-identical (golden test); frozen 200 reproduces cache-only (v0.1
84.0%, v0.2 85.0%).

- `redstring mcp`: read-only MCP server (stdio) with `search`, `get_document` and `ask`. Optional extra
  `redstring-kg[mcp]` (`mcp>=1.10,<2`). Strict input bounds, unknown arguments rejected, structured output, results
  marked as untrusted content, actionable errors. `get_document` serves indexed documents only (path-traversal tests).
- `search` always returns k passages ranked by similarity, each with its `score`; the description tells the client
  to check relevance. No relevance flag: a `weak_match` hint (score below 0.62, measured on MultiHop-RAG) was built
  and removed before release because it flagged correct answers on other documents (docs/backlog.md #9).
- `Redstring(..., read_only=True)` / `Store(..., read_only=True)`: opens an existing, current index with SQLite
  `query_only`; no table creation or migration; `index()` / `extract()` refuse.
- `redstring setup <claude-desktop|cursor|claude-code> <folder>`: writes the client's MCP config (backup, atomic
  write, other entries kept; `--config`, `--name`, `--force`, `--allow-index`, `--env` with a plain-text warning,
  `--uvx`); for Claude Code runs or prints `claude mcp add --scope user`. On Windows it checks both the standard and
  the Microsoft Store config locations; the README lists both, with the Store install's log folder
  (`%LOCALAPPDATA%\Claude\logs`).
- `redstring mcp --folder <folder>`: creates the index if missing and indexes new and changed files in the background
  after the server is up; results carry `indexing: {state, done, total}`. `--allow-index` adds `index_new_files`.
- One writer per index: `redstring index` takes an OS lock on `.redstring/redstring.db.lock`; a second writer stops
  with "Another Redstring process is indexing this folder".
- **Behaviour change:** `redstring index` skips a file whose real path is outside the folder (a symlink pointing
  out), reported as `skipped: link points outside the folder`. A file indexed before that is now such a link is
  removed from the index in the same run.
- `index` records `meta.last_indexed_at` when it changes the index; readers reload only when it (or the document
  count) moves.

## 0.2.1 (2026-12-13)

See `docs/releases/v0.2.1.md`. Fixes from a stress test on 487 real documents / 68,906 chunks. Index schema unchanged;
v0.1 answers byte-identical; frozen 200 reproduces cache-only (v0.1 84.0%, v0.2 85.0%).

- Embedding batch size 32 (was 256): peak RSS 1,741 MB instead of 9,719 MB re-indexing the same 97 real documents
  (15,237 chunks; one run each), byte-identical vectors. `redstring index --embed-batch-size N`, `Redstring(folder).index(embed_batch_size=N)`.
- A file that fails to read or embed is skipped with a reason; the run continues. A file indexed before keeps its
  previous version (`re-read failed, kept previous version: …`).
- Lone surrogate characters in PDF/DOCX text (from pypdf) become U+FFFD instead of crashing the tokenizer.
- `redstring extract` now processes PDF and DOCX files (0.2.0 skipped every one as "changed since indexing"). This
  costs LLM tokens: the estimate shows documents, chunks, calls and an approximate cost and asks first (`--yes`
  skips the prompt).
- Indexes built by 0.2.0 stay valid: text, PDF and DOCX files are all reported unchanged.

## 0.2.0 (2026-12-07)

See `docs/releases/v0.2.0.md`. Default behaviour is unchanged: the v0.1 profile stays the default and v0.1 answers
are byte-identical.

- `--profile v0.2` (opt-in answer profile from Phase 5 Part 1). On the frozen 200 MultiHop-RAG dev questions
  (label mode) v0.2 scores 85.0% vs v0.1 84.0%: **within noise** (5 lost, 7 gained; exact McNemar p = 0.77, not
  significant). On the sealed Round 3 it tied (5 / 5 / 5), so it is not the default.
- PDF and DOCX loaders as optional extras: `redstring-kg[pdf]` (pypdf), `redstring-kg[docx]` (python-docx). Same
  metadata rules as text files; PDF citations carry page numbers, DOCX cites by line. Without the extra, the files
  are listed as skipped. Limits in the README.
- Extraction cleaning (PDF/DOCX only): ligatures to letters, repeated PDF headers/footers and contents dot leaders
  dropped, line-end hyphenation rejoined, PDF page labels used for citation pages (`page_numbering` in `--json`),
  DOCX title from the first short paragraph when no heading style, DOCX cell lines joined with `; `.
- PDF/DOCX fingerprints include the extractor version (`loaders.EXTRACTOR_VERSION`): a change in extraction
  re-extracts those files on the next `index`; text files are unaffected. A DOCX title taken from the first
  paragraph is recorded as `metadata_from` `"first_paragraph"` (was `"heading"`).
- **Index schema version 2** (nullable `page_start` / `page_end` on chunks, `page_labels` on documents). An index built by v0.1.x is migrated
  forward automatically the first time this version opens it. **Older versions cannot read a migrated index**: they
  stop with "built with other settings"; delete `.redstring/` and index again with that version if you go back.
- `redstring chunks --json` rows gain `page_start` / `page_end` (null for text files).
- Experimental settings, **off by default and off in `--profile v0.2`** (turn on with `--set`):
  - `scope_check`: flags answer sentences that present an old state as current. Failed its precision criterion
    (59% false positives on Northstar). [docs/phase5_part2_step1_results.md](docs/phase5_part2_step1_results.md)
  - `conflict_check`: reports disagreeing values between passages. Precision 50% / 0%, recall 3 of 7 known
    disagreements. [docs/phase5_part2_step2_results.md](docs/phase5_part2_step2_results.md)
  - `grade_evidence`: rule-based sufficient / weak / missing grade in `--json`. Predicted abstention worse than the
    model's own (J 0.00–0.47 vs 0.79–0.90). [docs/phase5_part2_step3_results.md](docs/phase5_part2_step3_results.md)

## 0.1.0

See `docs/releases/v0.1.0.md`.
