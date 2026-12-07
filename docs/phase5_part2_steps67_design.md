# Phase 5 Part 2, Steps 6–7 design: independent LLM judge, PDF/DOCX loaders

Date 2026-12-07. Status: **approved with changes** (changes 1–5 of the review folded in below). Nothing here has been run. Steps 1–3 closed negative (results docs
for each); Step 4 skipped by the fixed rule; Step 5 is not part of this design.

## 1. Step 6: an LLM judge from another model family

### 1.1 Purpose

A grader that is not gpt-oss, for Phase 7 evaluations, so the system under test and its grader don't share blind
spots. Step 6 measures whether it agrees with existing labels well enough to use. It changes no package behaviour
and no verdict of Steps 1–3.

### 1.2 Model and calls (fixed now)

- **Model:** OpenRouter `google/gemma-4-31b-it:free` (Google Gemma 4, 31B, dense). Checked in OpenRouter's public
  model list on 2026-12-07; it is already the pinned `judge` route in `redstring.llm`. Different family from
  gpt-oss (OpenAI) and from Claude (the Northstar grader, 1.3).
- Temperature 0, one provider, **no fallback**, every call cached under the research cache with prompt versions
  `judge6-redocred-v1`, `judge6-rubric-v1`, `judge6-scope-v1`, `judge6-conflict-v1`. If the ID disappears or
  starts failing during the runs, the runs stop and I report; no switch to another model.
- **Rate limits.** Free OpenRouter models allow ~20 requests/minute and a daily cap (50/day without account credits,
  1,000/day with). Calls are batched (one per Re-DocRED document, one per answer) to ~260 in all (1.6). If the
  account has the low cap, runs proceed under it across days with the cache; the model is never switched mid-run.
Spend: $0.
- **Prompts written once, before any validation run**, from the existing rubric texts. Only a format check is
  allowed beforehand: 2 Re-DocRED **dev** documents (not in the validation set) to confirm the reply parses. No
  prompt change after seeing a validation result; a parse bug fix is recorded with what changed and why.

#### Amendment A1 (2026-12-07, before any score was computed or viewed): paid route, one pinned provider

- **Reason.** The free route's shared upstream pool (`google/gemma-4-31b-it:free`, Google AI Studio) returned
  429 "temporarily rate-limited upstream" for ~3 hours: 2 of the 27 documents holding the 40 labelled claims were
  judged. The key's own daily quota stayed 50/50 throughout, so the limit was the shared pool, not the account. No
  score had been computed or viewed (`score-redocred` never run; `score_redocred.json` does not exist).
- **Same model, paid route:** `google/gemma-4-31b-it` (not `:free`), same weights.
- **One provider, no fallback**, via OpenRouter provider routing: `provider = {"order": ["open-inference/bf16"],
  "allow_fallbacks": false}`. OpenInference is the only endpoint listed as non-quantised (bf16) in OpenRouter's
  endpoint list for this model on 2026-12-07 (context 65,536; $0.10 / $0.34 per million input / output tokens).
  The provider that served each call is recorded with the reply.
- **All 27 documents on one setup.** The 2 documents judged on the free route are re-judged on the paid route.
  Their free-route outputs stay in the cache and in `results/judge6/redocred_judge_free_route.json`; no number
  uses them. The 2-document dev format check (free route, parse only) is not a validation number and is kept.
- **Spend cap $1.** Cost per call is summed (OpenRouter's reported cost, else tokens × the listed price); a run
  stops and reports before the next call once Step 6 spend exceeds $1.
- Unchanged: prompts and prompt versions, temperature 0, `max_tokens` 4000, gates, scoring code, order of runs
  (Re-DocRED headline on the 40 labels first, reported, then Northstar and the secondary sets).

### 1.3 Primary validation (gold or external labels)

**A. Re-DocRED fact correctness: headline on your labels.** Gold is incomplete (Phase 2: relation F1 0.238
while a hand spot check found 72.5% of claims correct), so judge vs gold would mostly measure gold coverage, not the
judge. The headline set is therefore labelled by you:
- 40 of the 506 claims, `random.Random(6)`, stratified 20 gold-matched and 20 not, shuffled together. Written to
  `results/judge6/redocred_label_me.json` (+ a readable `.md`): document text, claim (subject, relation and its
  description, object), evidence span. **No gold label and no judge output** in the file; the stratum can only be
  recovered from the 506-claim run file.
- You label each `correct` / `incorrect`. The judge is run only after the labels are returned and committed.
- Headline = Cohen's κ, judge vs your labels, bootstrap CI over claims (10,000, seed 0).

**A2. Re-DocRED vs gold (secondary).** The 506 claims of the Phase 2 final run
(`results/redocred_test50_wandb_extract-v4_medium_2pass_final.json`, 50 test documents, 260 correct). Label
`correct` = the claim matches a human-annotated Re-DocRED triple (the Phase 2 scorer). The judge sees the document
text and that document's claims (subject, relation with its schema description, object, evidence sentence) and
answers correct / incorrect per claim. Known label noise: a true fact missing from the gold set counts as incorrect.
I will review 20 judge–gold disagreements (seed 0) and report how many are gold gaps; this is disclosed beside the
number and does **not** change it.

**B. Northstar rubric grades.** Answers with existing 0–10 rubric grades (factual 4, evidence 3, completeness 2,
calibration 1): Rounds 1–2 blind A/B (`results/northstar/ab_r12/grades.json`, 26 pairs = 52 answers), Round 3
blind package (`results/northstar/round3_package/grades.json`, 15 pairs = 30 answers), and the original Round 2
grades of the Groq answers (`reports/round2_results.csv`, 15 answers whose text is in `round2_raw/`). Round 1's
original Groq answers are included only if their text is in the repo; the count is reported. The judge gets what
the grader got (question, expected answer, gold evidence, the answer with its cited passages) and scores the four
components. Round 3 material is read only from `results/northstar/round3_package/` in this repo.

**Disclosure (approved):** these Northstar grades were made by Claude Code sessions (Round 3 by a fresh, blind
session), not by a human. It stays a primary check, reported as "agreement with a Claude grader, not human".

### 1.4 Metrics and the usability threshold (fixed now)

- **Headline:** Cohen's κ between judge and your labels on the 40 claims (A), 95% CI from a bootstrap over claims
  (10,000, seed 0); raw agreement and the confusion matrix beside it. Secondary: κ vs Re-DocRED gold on all 506
  (bootstrap over documents) and the 20-disagreement gold-gap review.
- **Northstar** (labelled everywhere as **agreement with a Claude grader, not human**): Spearman ρ between judge total and grader total (0–10), 95% CI from a bootstrap over questions
  (pairs from one question resampled together; 10,000, seed 0). Reported beside it: κ on pass/fail (score ≥ 8) and
  quadratic-weighted κ per component.
- **"Judge usable for Phase 7"** requires both:
  1. κ vs your labels ≥ 0.60 and its 95% CI lower bound ≥ 0.30 (wider at n = 40);
  2. Northstar ρ ≥ 0.60 and its 95% CI lower bound ≥ 0.30.
  Otherwise the judge is recorded as not usable and Phase 7 keeps self-graded / human grading with disclosure.

### 1.5 Secondary: is the time-scope judgement model-specific? (self-labelled, not gold)

Clearly labelled as **self-labelled**: the labels are mine, from Steps 1–2, made with knowledge of the design.

- **Step 1 sentence tags.** The answer sentences I labelled in Step 1 (Northstar fires of the s1/fx runs and the
  45 reviewed MultiHop fires: 30 in section 4, 15 in the fix pass). Labels are transcribed from the Step 1 results
  doc into `results/judge6/step1_labels.json` **before** the run, unchanged. The judge gets the same input as the
  tagger (sentence, its cited passages with dates, corpus newest date) and the same three tags. Measure: share of
  my FPs it repeats (tags `ongoing`/`event_outcome` where I labelled `source`), vs gpt-oss's 100% on that set by
  construction (they were its fires), and its tag on my TPs.
- **Step 2 conflict flags.** The 34 reviewed items (22 Northstar, 12 MultiHop) plus the known disagreements D1–D7.
  The judge gets the two passages and the stated pair and answers: real disagreement about one attribute's current
  value / values for different periods or things. Measure: precision on the 34 vs gpt-oss's 11/34, and how many of
  D1–D7 it calls real.
- **Reading rule, fixed now:** "the failure is (at least partly) model-specific" requires **both**, in both sets:
  the judge repeats **at most half** of gpt-oss's false positives, **and** confirms **at least half** of the true
  positives (real scope violations in Step 1; real disagreements among the 34 and D1–D7 in Step 2). Both counts are
  reported. Otherwise "not model-specific with these prompts". No threshold retuning, no
  prompt change, and no Step 1–3 verdict changes either way. It only informs whether Phase 7 should try a different
  model for these judgements.

### 1.6 Calls

| set | calls |
|---|---|
| Re-DocRED format check (dev) | 2 |
| Re-DocRED: 40 labelled claims (within the 50 document calls) + all 506 | 50 |
| Northstar rubric | ≤ 97 (+ Round 1 if present) |
| Step 1 sentences | ~80 |
| Step 2 items + D1–D7 | 41 |
| **total** | ~270, $0 |

### 1.7 Deliverables

`research/judge6.py` (runs and scoring), `results/judge6/*.json`, `docs/phase5_part2_step6_results.md`. Scoring
code is committed before the validation runs ("scoring code fixed before results"), as in Step 3.

## 2. Step 7: PDF and DOCX loaders

### 2.1 Packaging

- Extras: `redstring-kg[pdf]` → `pypdf` (pure Python, BSD); `redstring-kg[docx]` → `python-docx` (MIT). Neither
  is imported at module load. The core install and its dependency list are unchanged (deptry check stays green).
- `ingest.EXTS` gains `.pdf` and `.docx` **only for scanning**. If the extra is not installed, such a file is
  skipped and the index report lists it with `install redstring-kg[pdf]` (or `[docx]`); indexing does not fail.
  This is the one visible change for core users with PDFs in a folder: a new line in the report, nothing indexed.

### 2.2 Text and positions

- **PDF:** text per page via `pypdf` (`extract_text()`), pages joined with a blank line. **DOCX:** paragraphs in
  order; tables as one line per row, cells joined with ` | `; headers/footers, comments and footnotes skipped.
- Chunk positions (chars, lines) refer to this **extracted text**, which is deterministic for a given file and
  library version. The citation stays `file lines a–b`; for PDFs the chunk also records its page range, shown as
  `file p. 3 (lines a–b)`. Nullable `page_start/page_end` on chunks: schema version bump with a forward
  migration that leaves existing rows NULL, **tested on an index built by v0.1.0**. CHANGELOG notes that older
  versions cannot read a migrated index. **DOCX cites by line** (no pages).
- Fingerprint = SHA-256 of the file bytes + sidecar row, as now, so re-indexing is incremental as for text.

### 2.3 Metadata: same rules as text files

Order unchanged: `metadata.jsonl` sidecar → (no front matter in these formats) → file name date / title fallback.
Title fallback: DOCX first paragraph in style `Title` or `Heading 1`, as the first markdown heading is used now;
PDF: the file stem. **Embedded document properties are not used** (PDF `CreationDate`, DOCX `core.created`):
like file modification time, they record when a file was made or converted, not the document's date. Embedded
title and author are also ignored, to keep one rule for every format.

### 2.4 Limits (stated in README and `--help`)

- **Scanned PDFs** (no text layer): no OCR. A PDF yielding under 20 characters per page on average is skipped and
  reported as `no text layer (scanned?)`.
- **Encrypted PDFs**: skipped and reported.
- **Complex tables**: merged cells, nested tables and multi-column PDF layouts come out in reading order the library
  gives; column alignment and cell spans are lost. Text in PDF tables may interleave.
- Images, charts, text boxes and DOCX tracked changes (only accepted text is read) are not indexed.
- `.doc` (binary Word) and other formats are not supported.

### 2.5 Tests

- Small fixture files committed under `tests/fixtures/loaders/`: a 2-page text PDF, a PDF with no text layer, an
  encrypted PDF, a DOCX with a Heading 1, a table and a date in its file name, and a sidecar row for one of them.
- Tests: extracted text and page ranges; metadata order (sidecar wins, file name date, Heading 1 title, embedded
  dates ignored); scanned and encrypted skipped with reasons; incremental re-index; missing-extra path (simulated by
  blocking the import) lists the file and indexes nothing. Loader tests use `pytest.importorskip`; CI installs
  `[dev,pdf,docx]` so they run there.
- The v0.1 golden test runs unchanged and must stay byte-identical; a separate test checks that a folder of only
  `.md/.txt` gives the same index with and without the extras installed.

## 3. Order and stop points

1. Commit this doc (approved with changes).
2. Step 6a: generate the 40-claim labelling file; stop for your labels.
3. Step 7 meanwhile (independent of the judge): build, tests, CI; report; stop.
4. Step 6b after your labels: transcribe self-labels, commit scoring code, format check on 2 dev documents,
   validation runs, report; stop for review.
