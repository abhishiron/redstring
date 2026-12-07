# Phase 5 Part 2, Step 7 results: PDF / DOCX loaders

Date 2026-12-07. Design: `docs/phase5_part2_steps67_design.md` section 2 (approved with changes). Code: 0ddb43f,
5a5cb94 (owner-password-only PDFs open; PDF citations shown by page). Report only: no fixes made from section 3.

## 1. Schema 2 migration on the research indexes

All five research indexes were copied outside the repo first (`redstring_index_backups/2026-12-07/`, with
`SHA256SUMS`), then opened with schema 2 (migrated; existing chunks keep NULL pages).

| check | result |
|---|---|
| frozen 200, v0.2, cache only, vs `results/phase5/label_v0.2_words.json` | 200/200 cache hits, 200/200 same labels and context documents, **85.0%** (`label_s7_migrated_v0.2_words.json`) |
| frozen 200, v0.1, cache only, vs `results/dev_wandb_decomp2-2000_t0_n200.json` | 200/200 cache hits, 200/200 same labels and context documents, **84.0%** (`label_s7_migrated_v0.1_words.json`) |

## 2. Real-world files

Indexed a scratch copy of the folder (nothing written into it), with `[pdf,docx]` installed. Files: two of yours
(`synopsis2.pdf`, `cyprus-russia-dta-1998.pdf`) and three public PDFs downloaded into its `downloads\`:

- RFC 9110, https://www.rfc-editor.org/rfc/rfc9110.pdf (194 pages);
- BERT, arXiv 1810.04805, https://arxiv.org/pdf/1810.04805 (16 pages, two columns);
- Federal Reserve Board, *110th Annual Report 2023*,
  https://www.federalreserve.gov/publications/files/2023-annual-report.pdf (222 pages; my choice for item 3).

Result: 4 added, 1,986 chunks, 313 s (CPU embedding). `cyprus-russia-dta-1998.pdf` **skipped with
`no text layer (scanned?)`**, as intended. A real .docx was added afterwards (`CampusOne_Research_Paper.docx`, an
IEEE-style paper, two-column sections) and indexed the same way: 56 chunks, cited by line (pages NULL); section 4.

## 3. Extraction problems found (no fixes)

| problem | RFC 9110 | BERT | Fed report | your synopsis (1 p.) |
|---|---|---|---|---|
| repeated page header/footer | every page: `RFC 9110 HTTP Semantics June 2022` + `Fielding, et al. Standards Track Page N`; in **241 of 892 chunks** | none | `110th Annual Report \| 2023` on 102 pages; in **130 of 963 chunks** | none |
| line-break hyphenation left in text | 65 (`comma-⏎separated`; also real hyphens split: `User-⏎Agent`) | 332 (`representa-⏎tion`, `pre-⏎train`, `ﬁne-⏎tuned`) | 671 (`poli-⏎cymaking`, `Organiza-⏎tion`) | 0 |
| ligature characters (`ﬁ ﬂ ﬀ ﬃ`) | **2,457**, in 792 of 892 chunks | 157, in 88 of 127 chunks | 11 | 0 |
| multi-column order | n/a | **correct**: left column, then right (abstract → "1 Introduction" in order) | figure captions interleave with running text mid-sentence: `…market for con-⏎Figure 1.1. The Federal Reserve System's unique structure…` | n/a |
| figures / diagrams | ASCII diagrams kept as text (fine) | figure labels become word salad: `E[CLS] E1 E[SEP]... EN E1' … Tok 1 [SEP]… Question Paragraph` | charts' axis labels as text | n/a |
| empty / near-empty pages | 0 | 0 | 9 (pp. 2, 6, 20, 58, 88, 108, 146, 221 empty; p. 107 only "Appendixes") | 0 |
| contents noise | none | none | 48 dot-leader lines (`1 Overview ……………`) in the table of contents | none |
| metadata | title = file stem; no date or source (expected: same rules as text files, embedded properties ignored) | same | same | same |

Notes:
- **Ligatures matter most for retrieval:** `ﬁne-tuned` does not match a query word `fine-tuned` in keyword search,
  and most RFC chunks contain one. Unicode NFKC normalisation of extracted text would fold them.
- **Headers/footers** land mid-chunk at page breaks (a quarter of RFC chunks), and so does hyphenation at line
  ends. Both add noise words; neither breaks citations. 235 RFC and 262 Fed chunks span two pages and show as
  `p. N–N+1`.
- Empty pages cost nothing (no chunk) but count toward the scanned check's average; a mostly-blank PDF with little
  text could be skipped as "scanned". Not observed here.
- Page numbers shown are PDF page indices (1-based), not the printed page labels (RFC's printed "Page 21" is the
  PDF's page 22).

Possible fixes, for your decision (none made): NFKC on extracted text; drop lines repeated on ≥ 30% of pages at a
page's top or bottom; join `word-⏎word` when the joined word is lower-case on both sides; drop dot-leader lines.

## 4. Real DOCX (`CampusOne_Research_Paper.docx`)

- **Text complete, reading order correct.** 4,490 words extracted vs 4,459 in `document.xml` (the difference is the
  ` | ` cell separators). The two-column sections come out in logical order (DOCX stores text in order; columns are
  only layout). Each of the 4 tables sits after its caption (`TABLE I ⏎ Implementation Components…` then
  `Subsystem | Technology / files | Responsibility…`). No text boxes, footnotes, endnotes, comments, headers,
  footers or tracked changes in the file, so nothing was lost there.
- **Title not found:** all 106 paragraphs use style `Normal`; headings are formatted by hand, not styled. The title
  falls back to the file name (`CampusOne_Research_Paper`), and section headings (`I. Introduction`, `A. Campus
  and Learning Management Systems`) are plain text, not chunk headings.
- **Multi-line cells break the one-line-per-row rule:** the author block is a 1 × 4 table whose cells hold
  name / role / affiliation on separate lines, so the row comes out as
  `Garv Goel ⏎ Independent Student Researcher ⏎ MSIT Delhi, India | Aryan Mishra ⏎ …`, and cell boundaries fall
  mid-line. Data tables (one line per cell) are clean: `Area | Checks`, `Authentication and lockout | 8`.
- **3 figures** (images) are not indexed; their captions and in-text references are (`Fig. 1. CampusOne component
  structure…`).
- No merged cells, equations or content controls in this file, so those cases remain untested on a real document.

## 5. Fixes (PDF/DOCX path only) and before / after

Fixes, each with a unit test (`tests/test_loaders.py`): ligatures ﬁ ﬂ ﬀ ﬃ ﬄ ﬅ ﬆ → letters (not NFKC); line-end
hyphenation joined without the hyphen only if the joined word occurs unhyphenated elsewhere in the document, else
kept with its hyphen; lines (digits as a placeholder) among the top/bottom 2 lines of ≥ 30% of pages dropped from
those positions, for ≥ 4 pages; contents lines (a run of 8+ leader dots, then a page number) dropped; PDF page
labels used when the PDF defines `/PageLabels`, else positions (`page_numbering` in `--json`); DOCX title from the
first paragraph if no Title/Heading 1 and under 200 characters; DOCX cell lines joined with `; `. CI sets
`REDSTRING_REQUIRE_EXTRAS=1` so loader tests fail instead of skipping without the extras.

Dot-leader rule: the first version (leaders at least as long as the entry) left 6 long Fed contents entries; it was
changed to the 8-dot run before the counts below.

Same files, fresh scratch index (chunk-level counts; chunk text reflows line breaks, so hyphenation is counted as
`word- word`):

| document | chunks | header/footer chunks | chunks with ligatures | `word- word` splits | dot-leader runs |
|---|---|---|---|---|---|
| RFC 9110 | 892 → 859 | 238 → 0 | 792 → 0 | 49 → 3 | 0 → 0 |
| BERT | 127 → 123 | – | 88 → 0 | 314 → 0 | 0 → 0 |
| Fed annual report | 963 → 943 | 129 → 1 | 6 → 0 | 690 → 13 | 61 → 0 |
| CampusOne .docx | 56 → 56 | – | 0 → 0 | 0 → 0 | 0 → 0 |
| synopsis2.pdf | 4 → 4 | – | 0 → 0 | 0 → 0 | 0 → 0 |

- The 16 `word- word` left are real suspended hyphens (`low- and moderate-income`, `transport- or session-layer`),
  correctly kept; `comma-separated` and `User-Agent` survive in RFC 9110.
- The 1 Fed header left is on the contents page, where it shares a line with the roman page number (`ii 110th
  Annual Report | 2023`), so its digit-placeholder key differs.
- Page labels: BERT defines them (citation `p. 1–2`, `page_numbering: label`); RFC 9110 and the Fed report don't
  (positions). A Fed chunk spanning the cover and blank pages shows `p. 1–5`.
- DOCX: title now `CampusOne: A Cloud-Native Campus Management System` (first paragraph); the author row is
  `Garv Goel; Independent Student Researcher; MSIT Delhi, India | Aryan Mishra; …`.
- `cyprus-russia-dta-1998.pdf` still skipped as `no text layer (scanned?)`.
- **Existing indexes keep their old extraction**: the fingerprint is the file bytes, so a PDF/DOCX indexed before this
  change is re-extracted only when the file changes or `.redstring/` is deleted (noted in the README).
- Not fixed: the DOCX title's `metadata_from` says `heading` also when it came from the first paragraph.
