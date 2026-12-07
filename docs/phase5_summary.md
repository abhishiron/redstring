# Phase 5 summary

Date 2026-12-07. Phase 5 set out to fix what user testing found (Part 1) and to try external checks on answers:
time and scope, conflicts, evidence grading, and an independent judge (Part 2). It also added PDF and DOCX loaders.
Detailed results are in the linked documents. Each decision rule was fixed before its run.

## Part 1: the v0.2 profile ([design](phase5_design.md), [Round 3](phase5_round3_results.md))

- The Round 1–2 fixes were built behind settings. Grouped as `--profile v0.2`: citation guard and word-level
  citation check, a temporal note, evidence-first answering and by-document context order.
- **Round 3 (sealed, 15 questions, blind pairs) was a tie.** Preference 5 / 5 / 5, mean score 8.53 vs 8.27, and one
  regression (R3-11, −5). Two of the three conditions failed, so **v0.1 stays the default and v0.2 is opt-in**.
- v0.2 measurably improved citation coverage (0 uncited sentences vs 7 of 38) and MultiHop fact recall (+4.9 points,
  CI +3.6 to +6.1). It costs more per question ($0.00073 vs $0.00061).

## Part 2: external checks ([design](phase5_part2_design.md))

| step | result | doc |
|---|---|---|
| 1 scope check | negative: 59% false positives on Northstar; not ready for v0.2, off | [Step 1](phase5_part2_step1_results.md) |
| 2 conflict detection | negative: precision 50% / 0%, recall 3/7; off | [Step 2](phase5_part2_step2_results.md) |
| 3 grade_evidence | negative: J 0.00–0.47 vs the model's own abstention at 0.79–0.90; dropped | [Step 3](phase5_part2_step3_results.md) |
| 4 CRAG loop | skipped by the fixed rule (Step 3 dropped) | — |
| 5 per-claim confidence | deferred: per-claim confidence belongs to the claim graph; the ask path uses chunks. Planned with Phase 6's `facts_about` tool | — |
| 6 LLM judge (Gemma 4 31B) | negative: κ 0.328 [−0.057, 0.658] against 40 human labels; gate not met | [Step 6](phase5_part2_step6_results.md) |
| 7 PDF / DOCX loaders | **shipped** as optional extras, schema 2 with forward migration, extraction cleaning | [Step 7](phase5_part2_step7_results.md) |

**Common cause (Steps 1–3 and 6).** Every check had to judge whether a piece of text answers a question for this
time, this thing and this relation. Code can check quotes, names and dates, but it can't make that judgement.
gpt-oss with an explicit rule in the prompt didn't make it reliably (Steps 1–2). A judge from another model family
didn't either: it tended to accept claims that are factually plausible but fail the relation as defined (Step 6,
an untested explanation). Meanwhile gpt-oss's own abstention, when it answers the question itself, beat every
external check (Step 3).

## Phase 5 gate items

| item | status |
|---|---|
| v0.2 better than v0.1 on sealed Round 3 (preference, mean, no regression) | **not met** (1 of 3): v0.2 kept opt-in |
| No regression on the frozen 200 MultiHop-RAG | **met**: v0.1 84.0%, v0.2 85.0%, 200/200 cache hits after schema 2 migration |
| v0.1 byte-identical (golden test) | **met** |
| Step 1 scope check kept in v0.2 | **dropped** |
| Step 2 conflict detection kept in v0.2 | **dropped** |
| Step 3 grade_evidence kept | **dropped** |
| Step 4 CRAG | **dropped** (skipped by rule) |
| Step 6 judge usable for Phase 7 | **not met** |
| Step 7 PDF / DOCX loaders | **met**: shipped, CI green |

## What this means for Phase 7

There is no validated LLM judge. Phase 7 evaluations should use exact-match scoring for MultiHop-RAG (the label
mode used throughout) and blind human or graded pairs for open questions, with the grader disclosed. Any LLM judge
proposed for Phase 7, whether a new model, a new prompt, or this model with a relation-aware prompt, needs new human
validation on a fresh labelled set before its numbers count. The 40 labels used here have been seen with this
judge's outputs and can't validate a revised prompt.
