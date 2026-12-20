# PDF and DOCX (optional extras, from 0.2.0)

This page covers the PDF and DOCX extras: installing them, how extracted text is cleaned and cited, their limits, and
upgrading an index from 0.1.x. Back to the [README](../README.md).

```bash
pip install "redstring-kg[pdf,docx]"      # or just [pdf] (pypdf) or [docx] (python-docx)
redstring index ./reports                 # .pdf and .docx files are indexed next to .md / .txt
redstring ask "What did the Q3 review conclude?"
```

```
[1] q3-review.pdf p. 4–5  Q3 review | 2026-10-02
[2] 2026-09-14 minutes.docx:12-18  Minutes | 2026-09-14
```

Without the extra, such files are listed as skipped by `redstring index` with the install hint; nothing else
changes.

## Citations and cleaning

Citations for a PDF give its pages (`report.pdf p. 2–3`), using the PDF's own page labels when it defines
them (`p. iv`), else page positions; `--json` says which (`page_numbering`) and keeps line ranges in the extracted
text. DOCX is cited by line. Extracted text is cleaned: ligatures (`ﬁ`) become plain letters; in PDFs, page
headers/footers repeated on 30% of pages (documents of 4+ pages) and contents dot-leader lines are dropped, and words
hyphenated at a line end are rejoined (`representa-⏎tion` → `representation`; `comma-⏎separated` stays hyphenated).
Lone surrogate characters produced by pypdf for some fonts become U+FFFD. A PDF/DOCX fingerprint includes the
extractor version, so files indexed by an older extractor are re-extracted on the next `index`.

## Limits

- **Scanned PDFs:** no OCR. A PDF without a text layer is skipped as `no text layer (scanned?)`.
- **Password-protected PDFs** are skipped (`encrypted PDF`); PDFs with only an owner password open normally.
- **Complex tables and merged cells:** text comes out in the library's reading order; cell spans and alignment are
  lost. DOCX tables become one `a | b` line per row, lines within a cell joined with `; `.
- **Multi-column layouts:** columns can interleave in the extracted text.
- **Images, charts, text boxes, DOCX headers/footers, comments, footnotes and tracked changes** are not read.
- `.doc` (binary Word) is not supported.

## Upgrading from 0.1.x

Opening an existing index with 0.2.x migrates it to index schema 2 (adds page columns; your text files are not
re-embedded). **0.1.x cannot read a migrated index**: it stops with "built with other settings"; to go back, delete
`.redstring/` and index again with 0.1.x. Indexes built by 0.2.0 work unchanged in 0.2.1.
