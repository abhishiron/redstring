# Non-news check for v0.5.0 (docs/v0.5.0_design.md D6)

- `corpus/`: **not in the repository** (ignored by git): not every file's licence allows redistribution (one is a
  translation marked "all rights reserved", and most Australian instruments embed the Coat of Arms). Put a local copy
  here to rerun the check; `research.nonnews.require_corpus` stops the runner, checker and sampler with a message if a
  file is missing or changed (matched by SHA-256). It holds 40 documents from the `redstring_test` corpus that are not in the Stage B index (16 PDF, 8 DOCX, 8
  Markdown, 8 text), chosen by `research/nonnews_select.py` (seed 20261224; rules and rejected candidates in
  `selection.json`). Copied without their metadata: Markdown front matter removed, PDF and DOCX document properties
  cleared, the `RS-...__` id prefix dropped from file names. Text as Redstring extracts it is unchanged (checked).
- `SOURCES.csv`: title, publisher, URLs, licence and SHA-256 of each copied file. Attribution lives here, outside
  `corpus/`, so it is not indexed. One row is withheld (file name, name in the title, links): a notice that names a
  private individual.
- `questions.json`: the owner's 12 questions (reduced from 30 before any run; design D7). Committed, and its SHA-256 recorded in the design document, before any
  evaluation run. Claude does not write or suggest questions or answers.

## Filling in `questions.json`

| ids | group | count |
|---|---|---|
| N01–N04 | `exact_term`: codes, section numbers, error codes, product names, acronyms | 4 |
| N05–N09 | `paraphrase`: few words shared with the answer passage | 5 |
| N10–N11 | `named_document`: the question names the document by title or file name; N10 by file name only (`by_file_name_only: true`) | 2 |
| N12 | `unanswerable`: `gold` stays empty, `answer` stays "Insufficient information." | 1 |

11 answerable questions are a sanity check, not evidence of an improvement (design D7).

Per question:

- `question`: the question as a user would type it.
- `gold`: one entry, `file` (name as in `corpus/`) and `quote`, a short verbatim passage (a sentence or less)
  from the text **as Redstring extracts it**. Main measure: the question counts as reached when every quote,
  whitespace-squashed and case-folded, is a substring of a passage sent to the answer call. A quote longer than a
  sentence can fall across two chunks and never count. For PDF and DOCX, copy quotes from the extracted text:
  `redstring index research/eval_sets/nonnews/corpus`, then
  `redstring inspect chunks <file> --json --db research/eval_sets/nonnews/corpus/.redstring/redstring.db`.
- `answer`: the short label (Yes / No / a name / a number, or "Insufficient information.").
- `accepted`: every other answer to count as correct, listed in advance. Scoring: normalised exact match
  (`redstring.answer.normalize`) against `answer` or any of `accepted`.
