# Northstar regression set (user testing, Rounds 1–2)

Design set for Phase 5. Fixes are developed against it, so it can show regressions but not that a fix works; that is
judged on the sealed Round 3 (kept outside this repository; never opened before the end of the phase).

| path | what |
|---|---|
| `corpus/` | the 26 dated Northstar / RouteBoard documents, byte-identical to the user-testing copy. This is the folder that gets indexed. |
| `corpus_README.md` | the dataset's README. Kept beside the corpus, **not indexed**: no date or source, and it holds a meta-instruction ("Treat the latest explicit decision as current…"). Rounds 1–2 had it indexed; it was never retrieved in Round 2. |
| `questions.json` | the 26 questions (Round 1: 1–11, Round 2: 12–26), expected answers corrected against the documents, evidence as `file:lines`, `gold_files`, `fail_if`, the round's observed score, verdict, rubric (Round 2), and failure tags. Round 1 verdicts and tags are **derived** from the report (`failure_tags_derived: true`). |
| `reports/` | the Round 1 report and the Round 2 evaluation, test plan and results CSV, as received. |
| `round2_raw/` | the recorded Round 2 `redstring ask --show-context` outputs (Groq gpt-oss-120b), Tests 12–26. Written by PowerShell as cp437-misdecoded UTF-8; `research.northstar.parse_raw` undoes that. |

`.gitattributes` keeps every byte as is (no CRLF conversion), so file hashes and character offsets stay stable.

Run: `python -m research.northstar run --name <name>` (results in `results/northstar/`), and
`python -m research.northstar citecheck-round2`.
