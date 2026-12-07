# Changelog

## Unreleased

- PDF and DOCX loaders as optional extras: `redstring-kg[pdf]` (pypdf), `redstring-kg[docx]` (python-docx). Same
  metadata rules as text files; PDF citations carry page numbers, DOCX cites by line. Without the extra, the files
  are listed as skipped. Limits in the README.
- **Index schema version 2** (nullable `page_start` / `page_end` on chunks). An index built by v0.1.x is migrated
  forward automatically the first time this version opens it. **Older versions cannot read a migrated index**: they
  stop with "built with other settings"; delete `.redstring/` and index again with that version if you go back.
- `redstring chunks --json` rows gain `page_start` / `page_end` (null for text files).
- Opt-in report-only checks added and left off (Phase 5 Part 2 Steps 1–3; see `docs/`).

## 0.1.0

See `docs/releases/v0.1.0.md`.
