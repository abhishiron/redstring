# Changelog

## Unreleased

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
- Opt-in report-only checks added and left off (Phase 5 Part 2 Steps 1–3; see `docs/`).

## 0.1.0

See `docs/releases/v0.1.0.md`.
