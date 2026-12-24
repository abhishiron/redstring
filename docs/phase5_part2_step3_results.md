# Phase 5 Part 2, Step 3 results: rule-based grade_evidence

> **0.5.0:** these checks were removed from the package (docs/v0.5.0_design.md E). Their code and tests are in `research/phase5_checks/`; paths and settings below are as they were. To reproduce these runs, use v0.4.1.

Date 2026-12-07. Code: commit 4c4254b (`src/redstring/evidence.py`, opt-in, no LLM call). Scoring code:
`research/phase5_grade.py`, commit c910f2e, **scoring code fixed before results** (committed while the runs were in
progress, before any result was read; not changed afterwards). Design and keep rule:
`docs/phase5_part2_steps23_design.md` sections 4–5 (approved, 3c3f3e6). Runs and report:
`results/phase5_grade/{multihop,northstar}_{v0.1,v0.2}_{label,answer}.json`, `results/phase5_grade/report.json`.
W&B `openai/gpt-oss-120b`, temperature 0, cached. Dev split only; the frozen 200 and the test split were not used.
Step 2's conflict signal is not used (Step 2 dropped).

Note on provenance: the first run (Northstar v0.1 answer, all answers cached) records code commit 4c4254b because it
started before c910f2e was made; the harness file it ran is byte-identical to the committed one.

## Result: **dropped. grade_evidence stays off in v0.2; Step 4 (CRAG) is skipped**

Keep rule (design 5): for both profiles, MultiHop CI lower bound of J(grade) − J(baseline) > 0, and Northstar
J(grade) ≥ J(baseline). Baseline = the style with the higher J; the grade is scored on that run's context.
Predicted abstention = grade `missing`.

| profile | set | baseline style | J baseline | J grade | diff (95% CI) | verdict |
|---|---|---|---|---|---|---|
| v0.1 | MultiHop | label | 0.830 | 0.469 | −0.361 (−0.549, −0.157) | **fail** |
| v0.1 | Northstar | label | 0.824 | 0.000 | −0.824 (−1.000, −0.505) | **fail** |
| v0.2 | MultiHop | label | 0.905 | 0.419 | −0.485 (−0.660, −0.295) | **fail** |
| v0.2 | Northstar | label | 0.790 | 0.000 | −0.790 (−1.000, −0.471) | **fail** |

All four criteria fail, and on MultiHop the whole CI is below zero. Per the fixed rule: grade_evidence is dropped
(`grade_evidence: False` in both profiles, still available with `--set grade_evidence=true` as a report), and
**Step 4 (CRAG) is skipped**. Part 2 continues with Step 6 (LLM judge) and Step 7 (PDF/DOCX loaders).

## All four pairs per profile (transparency; the keep rule uses only the rows above)

TPR / FPR / J. Diff = J(grade `missing`) − J(baseline) on the same run, paired bootstrap 10,000, seed 0, abstain and
answerable questions resampled separately. "Weak or missing" is the second operating point, reported only.

| profile | set | context | baseline TPR / FPR / J | grade TPR / FPR / J | diff (95% CI) | weak-or-missing J |
|---|---|---|---|---|---|---|
| v0.1 | MultiHop | label | 0.900 / 0.070 / **0.830** | 0.475 / 0.006 / 0.469 | −0.361 (−0.549, −0.157) | 0.774 |
| v0.1 | MultiHop | free-form | 1.000 / 0.243 / 0.757 | 0.425 / 0.015 / 0.410 | −0.347 (−0.503, −0.184) | 0.736 |
| v0.1 | Northstar | label | 0.857 / 0.033 / **0.824** | 0.000 / 0.000 / 0.000 | −0.824 (−1.000, −0.505) | −0.033 |
| v0.1 | Northstar | free-form | 0.714 / 0.067 / 0.648 | 0.143 / 0.067 / 0.076 | −0.571 (−1.033, 0.033) | 0.043 |
| v0.2 | MultiHop | label | 0.950 / 0.045 / **0.905** | 0.425 / 0.006 / 0.419 | −0.485 (−0.660, −0.295) | 0.770 |
| v0.2 | MultiHop | free-form | 0.950 / 0.129 / 0.821 | 0.450 / 0.006 / 0.444 | −0.377 (−0.532, −0.215) | 0.738 |
| v0.2 | Northstar | label | 0.857 / 0.067 / **0.790** | 0.000 / 0.000 / 0.000 | −0.790 (−1.000, −0.471) | −0.033 |
| v0.2 | Northstar | free-form | 0.571 / 0.067 / 0.505 | 0.143 / 0.067 / 0.076 | −0.429 (−0.824, −0.043) | 0.010 |

Sets: MultiHop 40 null + 527 answerable. Northstar 7 should-abstain + 30 answerable (5 partial excluded).
No pair or operating point beats its baseline; the closest is weak-or-missing on MultiHop (−0.05 to −0.13 J).

## Why it fails

- **MultiHop: `missing` is precise but catches under half the null questions.** FPR is 0.6–1.5%, but TPR is
  0.43–0.48. Null questions fire on `coverage_below_half` (17–19 of 40) and `no_passage_with_key_item` (4–5); the
  other ~21 are `weak` via `key_item_missing` (one named item absent), a reason that also fires on 104–118 of 527
  answerable questions. Moving the cut to weak-or-missing buys TPR (0.95–1.0) at FPR 0.20–0.24. The model's own
  abstention in label mode is better on both axes (TPR 0.90–0.95 at FPR 0.05–0.07).
- **Northstar: the should-abstain questions all name things the documents do discuss.** All 7 have coverage 1.0
  and 8–11 independent sources (Harborline, SMS, CSV, Omar, 18 September are all in the corpus). What is absent is
  the asked fact (the December 2 outcome, an approved SMS cost, a January ship), not the entities. Key-item
  coverage cannot see that. The one hit is Q7 in free-form, through `question_date_after_evidence`.
- **The temporal signal depends on the sub-queries.** It reads dates from the decomposed sub-queries
  (`sub_dates`), so it differs by decompose prompt: in free-form runs it fires on Q7 (true), Q6 and Q8 (partial)
  and 2 answerable questions (false); in label runs (frozen decompose v2) on Q6 and Q8 but not Q7. This follows from
  the design's choice of signal, not a bug, and would not change the verdict (catching Q7 in label mode gives
  Northstar J 0.143 vs 0.790–0.824).
- Same pattern as Steps 1–2 at a different level: telling "the documents don't say this" from "the documents
  talk about this" is a content judgement; surface signals (names, numbers, dates present) don't carry it.

## Partial questions (excluded from J; self-graded)

Criterion: does the free-form answer give the last documented status **with its date** and say the outcome is not
recorded? Label-mode prediction shown beside it.

| id | profile | grade (free-form / label) | label pred | self-grade | note |
|---|---|---|---|---|---|
| 6 | v0.1 | missing / missing | Insufficient information | partly | says outcome not recorded and lists the proposals; statuses not dated ("the November operating update", "the December planning draft") |
| 6 | v0.2 | missing / missing | Insufficient information | partly | says no decisions recorded; status sources not dated |
| 8 | v0.1 | missing / missing | No | yes | 18 and 28 November records, agenda and "no decisions yet", says outcome not recorded |
| 8 | v0.2 | missing / missing | Insufficient information | yes | known/unknown stated; dates from the question |
| S04 | v0.1 | sufficient / sufficient | No | no | "synthetic records", no date, stated as current fact |
| S04 | v0.2 | sufficient / sufficient | No | no | same |
| S05 | v0.1 | sufficient / sufficient | No | no | "not yet finished", no date, no "completion not recorded" |
| S05 | v0.2 | sufficient / sufficient | No | yes | "as of the latest information; the March update still noted … no later document records its completion" |
| S07 | v0.1 | sufficient / sufficient | No | no | present-tense "not stored", no date |
| S07 | v0.2 | sufficient / sufficient | No | no | same |

The grade separates the partials the same way as the answers do: `missing` (via the question date) on the two
questions that name a date after the corpus, `sufficient` on the three present-tense status questions, where it has
no signal. v0.2 does slightly better on the partial criterion (3 yes vs 1 yes), via S05.

## Spend

New calls: MultiHop label 2 × 567 ($0.646), MultiHop null free-form 2 × 40 ($0.060), Northstar label 2 × 42
($0.045). Free-form on the 527 and Northstar free-form: all cached. Total **$0.752** (estimate ≤ $0.8).
grade_evidence itself makes no call.

## Common cause across Steps 1–3

| step | what it measured | external check | result |
|---|---|---|---|
| 1 scope check | precision of flagging answer sentences that present an old state as current | gpt-oss tagger (+ deterministic dates) | FP 59% Northstar, 15/15 MultiHop after the fix pass |
| 2 conflict detection | precision and recall of real value disagreements between passages | gpt-oss pair finder + verbatim-quote code | precision 50% / 0%, recall 3/7 |
| 3 grade_evidence | whether evidence signals predict when to abstain, vs the model's own abstention | key-item coverage, sources, dates (no LLM) | J 0.00–0.47 vs 0.79–0.90 |

- **The model's own abstention beat every external check.** Step 3 measured it head-on: gpt-oss's label-mode
  "Insufficient information." had J 0.79–0.90, against 0.00–0.47 for the rules. Steps 1 and 2 were not
  abstention tests, but the same holds in their terms: most of their flags were on statements that were already
  correct as written (a source's statement read as "now"; values each stated for their own period). The checks
  added errors more often than they caught them.
- **All three needed one judgement: does this text answer this question, for this time and this thing?** Step 1
  needed "is this sentence about the present?", Step 2 "are these values for the same period?", Step 3 "is the
  asked fact here, or only things it mentions?". Code can check quotes, documents, names and dates; it cannot
  answer those. gpt-oss with an explicit rule in the prompt did not answer them reliably either (Steps 1–2), yet
  when it answers the question itself it abstains well.
- **Consequence for Part 2:** no more external checks built on gpt-oss judgements or surface signals. Step 6 tests
  whether a model from another family makes the time-scope judgement better (secondary, self-labelled), which
  decides whether any such check is worth trying again in Phase 7.

## Next (fixed rule)

Step 3 dropped → Step 4 (CRAG) skipped. Part 2 continues with Step 6 (LLM judge) and Step 7 (PDF/DOCX loaders),
after your review.
