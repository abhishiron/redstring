# Known issues backlog

Recorded 2026-12-14, after 0.2.1. Listed, not being fixed now.

1. **CHANGELOG and v0.2.1 release notes compare different runs.** They set 2.3 GB (Stage B, 68,906 chunks, batch 32
   at run time) against 9.7 GB (Stage A, 15,237 chunks, batch 256). Correct to the controlled before/after on the same
   Stage A input: 9,719 → 1,741 MB. **Fixed in the repository files on 2026-12-14; the published GitHub release text still has
   the old wording (owner edits it in the UI).**
2. **Future scope:** streaming ingest; resume within an embedding group; query-time memory (`Store.index` loads all
   vectors and chunk dicts).
3. **`ask` never uses claims or entities.** Phase 6 Step B exposes them through the MCP graph tools; whether they help an agent is Step C.
4. **No BM25 or hybrid retrieval.** Candidate experiment; measure a baseline first.
5. **The decomposition prompt lists sources only when there are 50 or fewer.** Confound for larger folders (the
   prompt changes with corpus size).
6. **The filename-date fallback can misread dates in file names.** A `metadata.jsonl` sidecar entry overrides it.
7. **Branch `followup-v0.3`** (opt-in v0.3 profile, unevaluated): needs a fresh question set (real_v2, written by the
   owner) before evaluation; merge only if it wins under rules fixed before the run. `real_v1` was used to diagnose
   these fixes and cannot evaluate them.
8. **Housekeeping (owner):** `.env` line 6; rotate the Groq key; delete old PyPI / TestPyPI tokens.
9. **Per-corpus relevance threshold.** 0.3.0 `search` returns scores but no relevance flag. A fixed `weak_match`
   threshold (score < 0.62, chosen on MultiHop-RAG tuning questions; docs/phase6_design.md A.9) was removed before
   release because it did not carry over:
   - new-user test (two short office notes): the passage holding the answer ("the tenant pays for heating
     maintenance") scored 0.516 and was flagged;
   - demo corpus (`redstring_demo`, owner's check): the flag did not separate relevant from irrelevant passages.
   Candidate: calibrate per index (for example from the index's own score distribution) and ship a flag only if it
   passes a check on corpora other than the one it was tuned on.
10. **Opt-in index tool / folder watching.** `--allow-index` adds `index_new_files` (re-index on request); the server
    otherwise indexes only at start. Candidate: watch the folder and re-index changed files while running, opt-in.
11. **Graph tools appear only at server start.** Registered when the index has claims at startup (or with
    `--graph-tools`). Not re-checked while running: FastMCP 1.x advertises `tools.listChanged: false` with no public
    way to change it, a `tools/list_changed` notification needs an async request context, clients differ in honouring
    it, and `extract` commits without moving the change marker readers poll. Candidate: re-check on a claims marker
    and notify, if clients handle it.
12. **Graph confidence is uncalibrated.** `high` / `medium` / `low` from grounding distance and supporting documents;
    3,903 of 4,081 MultiHop claims have one supporting document. Calibration needs a fresh labelled sample (>= 200
    claims). Entity names are merged only by `retrieval.norm` (no aliases, D4), and a path can join two claims from one
    list sentence (co-investors), which reads as a link it is not.
13. **Agents do not pick the graph tools.** Phase 6 Step C: offered search + graph tools, gpt-oss-120b called a graph
    tool on 0 of 200 frozen and 1 of 567 tuning questions. Candidate experiment (new, with its own fixed rules): a
    prompt or task where entity relations matter, on a fresh question set.
14. **Agent search answers fewer questions right than `ask`.** Step C, same host (HF / amazon-bedrock): search agent
    68.0% vs the `ask` pipeline 85.0% (McNemar p = 1.2e-6); null accuracy 52% vs 86%.
15. **README relative links on PyPI.** Fixed in 0.4.1: the PyPI description is built from README.md with relative
    links made absolute (`hatch-fancy-pypi-readme`, pyproject.toml); the repository README keeps relative links. Was: README relative links (docs/, LICENSE) don't resolve on PyPI; fix before the
    next release (absolute links in the PyPI description or a build-time rewrite).
16. **MCP startup-timing test is flaky on a loaded laptop.** `tests/test_mcp_server.py::test_startup_under_three_seconds`
    (median of 3 starts to the `initialize` reply, limit 3 s locally, 10 s on CI). Measured on 2026-12-24 on the
    development laptop (Windows 11, Python 3.13). Under load (other work running): failed in a full-suite run on
    v0.4.1, in 2 of 3 standalone runs on v0.4.1 and 1 of 2 on main (medians not recorded; those runs took 13-23 s
    against about 9-11 s for a passing run). Quiet machine, all passed: v0.4.1 medians 2.33, 2.43, 2.33 s (runs
    2.28-2.64 s); main medians 2.37, 2.53, 2.30 s (runs 2.23-2.58 s); full suite on v0.4.1 2.24 s. The margin is about
    0.5 s, so the test reflects machine load as much as startup cost. Test and limit unchanged; candidate: profile the
    import path, or a larger local limit.
17. **Matching a document by its title or file name** (out of 0.5.0; docs/v0.5.0_design.md section B). "The design
    paper" matches nothing unless the file has a `source` field. Draft rules: names from the title and the file stem
    (separators to spaces, trailing version / date / number tokens dropped); names made only of generic words
    (notes, report, readme, draft, ...) never match; a name matches as a whole phrase, longest first; more than 5
    documents for one phrase = ambiguous, no filter; matched documents act as a filter beside source and date. Needed
    or not: the v0.5.0 non-news set has only 2 named-document questions (reduced from 6, design D7), too few to
    decide; the decision needs more named-document questions later.
18. **Drop the copied text from the keyword index by saving headings.** 0.5.0's `chunks_fts` stores its own copy of
    each chunk's embedded text (+75.3 MB on Stage B, 68,906 chunks; contentless would be +25.2 MB), because
    sentences-v2 headings are embedded but not stored, and FTS5's contentless delete needs the exact original text.
    Candidate: a `chunks.heading` column, then a contentless table; migrated sentences-v2 indexes still lack headings
    until re-indexed (docs/v0.5.0_design.md G).
19. **Chunk ids can be reused after a file is deleted.** `chunks.id` is `INTEGER PRIMARY KEY` without `AUTOINCREMENT`,
    so SQLite gives a new chunk the id of a deleted one when the deleted chunks had the highest ids. Ranking reads the
    keyword index live but the chunks and vectors from a snapshot (`ask.Searcher`): until the snapshot reloads, a
    keyword hit on the new chunk can briefly boost the wrong old passage. 0.5.0 only skips ids missing from the
    snapshot. Candidates: `AUTOINCREMENT` for new indexes, or ignore keyword hits whose chunk changed since the
    snapshot.
20. **The MCP server reports the `mcp` library's version, not Redstring's.** `initialize` returns `serverInfo.version`
    1.30.0 (the installed `mcp` package) for Redstring 0.5.0, because `mcp_server.py` builds `FastMCP("redstring", ...)`
    without a version. Candidate: pass `redstring.__version__` to the server, with a test on the `initialize` reply.
    **Done in 0.5.1:** `initialize` reports Redstring's version (tests/test_mcp_server.py).
21. **`redstring search ... | head` can end in a `BrokenPipeError` traceback** (owner report). When the reader closes
    the pipe early, the next write raises and Python prints a traceback instead of exiting quietly. Not reproduced on
    Windows with the largest output (`--k 50 --json`, 54 KB), which fits the pipe buffer. Candidate: in `cli.main`,
    catch `BrokenPipeError`, point stdout at `os.devnull` and exit without a traceback (the usual Python recipe).
    **Done in 0.5.1:** a closed pipe exits with code 1 and no traceback, also on Windows, where it shows up as
    `OSError` EINVAL (tests/test_cli_fixes.py).
22. **`redstring search --k` above 50 shows a raw validation error.** The CLI checks only `--k >= 1` (`cli._positive`);
    the cap is the MCP tool's (`tools.K`, `le=50`), so `--k 400` ends with "Error: 1 validation error for Tools.search
    ... Input should be less than or equal to 50" and a pydantic link. It should be a normal argparse usage error
    naming the allowed range (1-50), and `--help` should state the limit ("passages to show, 1-50 (default 10)").
    Candidate: a range type in `cli.py` that reads the bounds from `tools.K`, with a test on the message.
    **Done in 0.5.1:** `--k 0` or `--k 51` is a usage error naming 1 to 50, and `--help` states the range; a test
    checks that `cli.MAX_K` and `tools.K` agree.
23. **A built-in general schema for `extract`, and a note when the news schema is used** (from user feedback, 24 Dec).
    `extract` defaults to `--schema news`, so notes and technical docs yield few facts unless the user writes a schema
    (docs/cli.md has an example). Candidate: a bundled general schema (`--schema general`) and a one-line note in the
    estimate when the default news schema is used. The prompt's domain text is fixed to "news articles"
    (`extract_folder.DOMAIN`); a general schema should change it too, and needs its own small check before it ships.
24. **Suggest likely duplicate entity names without merging them** (from user feedback, 24 Dec). Entities are merged
    only on case, punctuation and a leading "The" (`retrieval.norm`), so "Express" and "Express.js", or "Postgres" and
    "PostgreSQL", stay separate. Candidate: list likely pairs (for example in `redstring inspect entities`) for the
    user to review; never merge automatically.
25. **`redstring map`: an offline page of how the documents connect** (from user feedback, 24 Dec; in
    0.6.0). Lines are similar passages from the stored embeddings, not facts. Not built:
    a page of the extracted facts (entities, their facts and each fact's evidence line), which needs an index with
    claims.

(26 is used on the `extract-custom-schemas` branch.)

27. **`redstring map`: PDF headings without a two-level number are not detected** (found in the 0.6.0 review). Page
    names come only from headings like `2.3 Database design`. An unnumbered heading, such as a closing revision
    section ("Mnemonics for Quick Revision"), is missed, so its pages inherit the last numbered heading with
    "(continued)" and get the wrong name. Possible fix: read heading lines by font size from the PDF, which pypdf
    exposes; check it on several PDFs before relying on it.
28. **`redstring map`: a heading number repeated later can move a page name to the wrong page** (found in the 0.6.0
    review). When a number appears twice, its last use counts, so that a contents page without page numbers cannot
    name pages. A recap or summary that repeats `2.1 Relational databases` near the end therefore takes the name, and
    the page where section 2.1 starts becomes "(continued)". Possible fix: prefer the first use unless it sits on a
    page that looks like a contents page.
