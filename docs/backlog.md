# Known issues backlog

Recorded 2026-12-14, after 0.2.1. Listed, not being fixed now.

1. **CHANGELOG and v0.2.1 release notes compare different runs.** They set 2.3 GB (Stage B, 68,906 chunks, batch 32
   at run time) against 9.7 GB (Stage A, 15,237 chunks, batch 256). Correct to the controlled before/after on the same
   Stage A input: 9,719 → 1,741 MB. **Fixed in the repository files on 2026-12-14; the published GitHub release text still has
   the old wording (owner edits it in the UI).**
2. **Future scope:** streaming ingest; resume within an embedding group; query-time memory (`Store.index` loads all
   vectors and chunk dicts).
3. **`ask` never uses claims or entities.** Phase 6 exposes them through MCP tools.
4. **No BM25 or hybrid retrieval.** Candidate experiment; measure a baseline first.
5. **The decomposition prompt lists sources only when there are 50 or fewer.** Confound for larger folders (the
   prompt changes with corpus size).
6. **The filename-date fallback can misread dates in file names.** A `metadata.jsonl` sidecar entry overrides it.
7. **Branch `followup-v0.3`** (opt-in v0.3 profile, unevaluated): needs a fresh question set (real_v2, written by the
   owner) before evaluation; merge only if it wins under rules fixed before the run. `real_v1` was used to diagnose
   these fixes and cannot evaluate them.
8. **Housekeeping (owner):** `.env` line 6; rotate the Groq key; delete old PyPI / TestPyPI tokens.
9. **Per-corpus relevance threshold.** `search`'s `weak_match` uses a fixed 0.62, measured on MultiHop-RAG; it may not
   carry over to other corpora. Candidate: calibrate per index (for example from score distributions), or drop the
   flag if it misleads.
10. **Opt-in index tool / folder watching.** `--allow-index` adds `index_new_files` (re-index on request); the server
    otherwise indexes only at start. Candidate: watch the folder and re-index changed files while running, opt-in.
