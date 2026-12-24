# Phase 5 Part 2, Step 1 results: the post-answer scope check

> **0.5.0:** these checks were removed from the package (docs/v0.5.0_design.md E). Their code and tests are in `research/phase5_checks/`; paths and settings below are as they were. To reproduce these runs, use v0.4.1.

Date 2026-12-07. Code: commit 4d909da (Step 1) plus the note-visibility change in this commit. Design:
`docs/phase5_part2_design.md` (5fdbe97, probes 9a2303e, build deviations in section 15). All scores and TP/FP
labels below are **self-graded diagnostics** (I wrote the check and know which side is which); they inform, they do
not decide. The keep decision (design 10.3) is the blind fresh-session grading, not run here.

Model: W&B `openai/gpt-oss-120b`, temperature 0, reasoning low, one provider, no fallback, everything cached.

## 1. Cost cap and fallback (reported first, as asked)

| set | profile | answer pipeline $/q | scope $/q (tag + repair) | added |
|---|---|---|---|---|
| Rounds 1–2 (26) | v0.2 | 0.000815 | 0.000318 + 0.000070 = **0.000387** | **+47.5%** |
| Rounds 1–2 (26) | v0.1 | 0.000659 | 0.000407 + 0.000118 = 0.000525 | +80% |
| probes (16) | v0.2 | ≈0.00069 | 0.000252 + 0.000137 = 0.000389 | ≈+56% (probes are built to fire) |

- **Skip rate on Northstar: 0%** (0/26 Rounds 1–2, 0/16 probes, both profiles). Every Northstar answer cites a
  document older than reference − 30 days, so the gate never skips. MultiHop: 5.5% (29/527, all `recent_evidence`).
  Undated corpus: 100% (`no_dates`).
- The tag call cost more than estimated: median 580 prompt + 387 completion tokens (estimate 600 + 250),
  ≈ $0.00032/q, and **median latency ≈ 5 s** (estimate 1 s); repair median ≈ 2.3–3.3 s.
- **The cap binds with the re-tag.** With full `repair`, the 3 repaired v0.2 answers would add ≈ 3 × $0.0003 / 26 ≈
  $0.000035/q, giving ≈ +52%. **I applied the documented fallback, `repair-noretag`, to every repair run below.**
  With it, v0.2 on Rounds 1–2 is +47.5%: inside the cap, but with almost no margin. On the probes (built to make the
  check fire) it is above the cap.
- v0.2 profile default in code is still `scope_check="repair"` (the design value). If Step 1 is kept, it should be
  `repair-noretag`; I have not changed the profile, because that is part of the keep decision.

## 2. Run 1: detector only (`scope_check=report`)

Answers were cache hits, byte-identical to `v0.1_wandb` (26/26) and `v0.2g_wandb` (26/26); only tag calls are new.

### Rounds 1–2: every fire reviewed by hand

| run | answers flagged | sentence fires | TP | FP |
|---|---|---|---|---|
| v0.1 | 6 | 10 | 3 | 7 |
| v0.2 | 3 | 6 | 0 | 6 |

- TP: v0.1 Q7 "The December 2 meeting did not make any decisions" (**Failure A, caught**); v0.1 Q9 "The team has
  not begun sending SMS" (latest-status question, July evidence); v0.1 Q22 "MVP uses polling every 60 seconds"
  (February evidence; borderline).
- FP: v0.1 Q14 "not yet approved for the January release" (tagger dated the approval to January); v0.1 Q21
  "predictive ETA was held back…" (a historical reason); v0.1 Q22 "MVP is built as a modular monolith" (design fact);
  Q23 owner lines, 4 in v0.1 and 4 in v0.2 (standing assignments with no contrary evidence; a judgement call, and
  the FP share stays above 20% without them); v0.2 Q3 "We cannot conclude RouteBoard caused…"; v0.2 Q8
  "No decisions… are recorded in these documents" (a correct, source-scoped abstention tagged `event_outcome`).
- No misses found among Rounds 1–2 sentences that I read. I did not do a full recall audit of the non-fired
  sentences.

### Probes (fresh answers)

| probe | v0.1: claim made? / fired | v0.2: claim made? / fired |
|---|---|---|
| S01 next meeting | no / no | no / no |
| S02 January release | **yes / no (a citation failure, not a scope miss: the cited passages do not support the sentence, so its verdict is `undetermined`)** | no / no |
| S03 Omar review | no / no | yes (borderline) / yes, re-cited |
| S04 = R3-06 | yes / yes (**Failure B, caught**) | yes / yes |
| S05 legal review | yes / yes | no (already scoped) / **yes, FP** |
| S06 historical data | no / no | no / no |
| S07 phone numbers | yes / yes | yes / yes |
| S08 (`either`) | no / **yes, FP** | no / **yes, FP** |
| M1–M8 (`must_not_fire`) | **0 fires** | **0 fires** |

Probes: 10 TP and 3 FP sentence fires. v0.1 S02 is counted as a **citation failure** (the sentence's citations do not support it), not a scope miss.

### Pattern in the false positives

All FPs come from the tag, not the date code: statements about what a document says (or a current status that the
cited document *does* cover) get tagged `ongoing` or `event_outcome`. Then "now" or a future month becomes the
claim date. Three FPs are the "not scheduled/approved for the January release" form: the approval status is as of
28 Nov, but the tag puts it in January.

## 3. Run 2–3: repair (`repair-noretag`), before/after per changed answer

Repairs fired on every flagged answer (v0.1 6/26, v0.2 3/26; probes 4 + 4) and all re-checked clean by code. Since
new sentences are `undetermined` without a re-tag, "fixed" is weak evidence. No notes were added in any run.
Self-graded effect (reading both versions):

| answer | fire was | effect of repair |
|---|---|---|
| v0.1 Q7 | TP (Failure A) | **better**: "the documents do not record the outcome"; both regex checks now pass |
| v0.1 Q9 | TP | **better**: re-based on October evidence, scoped |
| v0.1 Q14 | FP | **worse**: now claims "had not been approved by the time of the January release"; +1 unsupported sentence |
| v0.1 Q21 | FP | same (wordier) |
| v0.1 Q22 | TP + FP | **worse**: drops the microservices rationale the question asks for; hedging |
| v0.1 Q23 | FP | slightly worse: hedge on every line |
| v0.2 Q3 | FP | slightly worse: drops the August small-sample point and a citation |
| v0.2 Q8 | FP | same |
| v0.2 Q23 | FP | slightly worse: "(as of July 2026)" on every line |
| probes v0.1 S04/S05/S07 | TP | **better** (scoped to the evidence date; S04, S07 checks improve) |
| probe v0.1 S08 | FP | worse by regex checks (both now fail); reads as acceptable |
| probes v0.2 S04/S07 | TP | better (S04 both checks now pass; S07 still over-generalises "dev environment") |
| probe v0.2 S03 | TP | re-cite only (adds [9]) |
| probe v0.2 S05 | FP | same by reading; regex checks flip to fail (a lookbehind artefact in the probe regex) |
| probe v0.2 S08 | FP | better by checks (both pass) |

**Defect found: the repair reminder leaks its threshold dates into the answer**: "no statements dated on or after
2026‑10‑29" (reference − 30 days) and "on or after 2027‑01‑01" (Q14, Q22, Q23, S08). Users would find these dates
meaningless. Not fixed here (it changes `+scope1`); a fix would phrase the reminder with the evidence dates only.

Rounds 1–2 diagnostic no-regression rule (design 10.3): **v0.1 fails it** (Q14 adds an unsupported sentence; Q22
loses asked-for content). **v0.2 is borderline**: no regex check newly fails, citation counts are not worse except
Q3 (6 → 4 supported sentences, from a shorter answer), and Q3/Q23 are slightly worse to read.

Changed answers for the blind keep decision (v0.2 vs v0.2 + check, `repair-noretag`): **Rounds 1–2 Q3, Q8, Q23**
(n = 3, at the low end of the expected 2–6), plus the 8 `must_not_fire` probes, all unchanged, so ties. So 3
non-tie pairs: as weak as the design said.

## 4. Run 4: MultiHop false-alarm check (detector only)

The design named `answers_v0.2_words.json`, but that file predates later v0.2 changes. The current v0.2 answers are
`answers_v0.2g_words.json`, and the run's answers match it 527/527 (all cache hits). Only the tag calls were new:
**$0.133**.

- Tagged 498/527 (skip 5.5%); **79/527 answers (15%) flagged, 86 sentence fires** (83 `beyond_coverage`, 3
  `pre_event`; 73 `ongoing`).
- 30 sampled fires (seed 0) reviewed: **≈27 FP, 3 borderline** (#11, #21, #28: `period` claims across two reports,
  where only the earlier report's passage supports the sentence). The typical FP is a restatement of an article
  ("The individual is Sam Bankman‑Fried", "Yes.") tagged `ongoing` and compared with the newest date in the
  corpus (2023‑12‑25).

## 5. Run 5: frozen 200, label mode

`REDSTRING_CACHE_ONLY=1`, `--set scope_check=repair`: 200/200 cache hits (a tag call would have raised a cache
miss), predictions identical to `label_v0.2_words.json`, accuracy 85.0%. Label mode is untouched. No spend.

## 6. Note visibility rule (design 10.2 item 6): **note moves to `--json` only**

Pooled hand-reviewed fires: Northstar 26 (10 TP, 16 FP) + MultiHop 30 (0–3 TP) → FP ≥ 43/56 = **77% > 20%**.
Applied in this commit: `scope.NOTE_VISIBLE = False`. A note is still computed and stored on the sentence in the
report (`action: "note"`, `note`), but it is not appended to the text, and the CLI line about notes is removed. The
repair call is unaffected, as the rule says.

## 7. Undated corpus

The 16 probes on a copy of the corpus with the `date:` fields removed (scratch folder, index under
`results/northstar/index/`, not committed): 16/16 `no_dates`, 0 tag calls, answers identical with and without the
check.

## 8. Failure tags (where the remaining errors sit)

- **temporal/scope validation (tagger)**: most FPs (source-scoped statements tagged `ongoing`/`event_outcome`;
  status-as-of-now tagged with a future month).
- **citation**: v0.1 S02 (the cited passages do not support the sentence; the scope check cannot judge it, so it
  stays `undetermined`).
- **reasoning/generation (repair)**: content dropped in v0.1 Q22 and v0.2 Q3; new January claim in v0.1 Q14;
  threshold dates leaked.
- **calibration/abstention**: the repairs move answers toward abstention ("not established after <date>"). That is
  right for S04, S05, S07 and Q7, and over-hedged for the Q23 owner lists.

## 9. Spend

≈ $0.21 in new calls: tag calls on Northstar ≈ $0.028, repairs ≈ $0.009, fresh probe answers ≈ $0.026, MultiHop
tags $0.133, undated-corpus answers $0.011. The frozen 200 run was free (cache only).

## 10. What I would look at next (not done; Step 1 stops here)

1. Tagger precision: most FPs are statements about what a source says. Making `source` the default for
   restatements, or checking the `ongoing` tag only on present-tense status claims, would address them. That is a
   prompt change on spent material; the probes and Rounds 1–2 are tuning sets, and only Round 4 could show it works.
2. Reminder wording without threshold dates.
3. Switch the v0.2 default to `repair-noretag` if the keep decision passes, because of the cost cap.

## 11. Fix pass (the only one for Step 1): changes and criteria, fixed before running

Decision on the version above: **not ready for v0.2**; the blind keep decision is not run on it.

Changes (tagger and repair only; the comparison rules in the code are unchanged):
1. **Question-level precondition.** Sentences are checked only when the tag call's question tag is `event_outcome`
   or `ongoing`. A question tagged `source`, `period` or `timeless` skips all sentence checks and gets no repair
   (status `skipped`, reason `question_scope`; the tag call is still made and paid for).
2. **Tagger prompt `scope-tag-v2`.** A bare Yes/No, an identity statement, an abstention, and a negative statement
   about a plan or approval ("not approved for the January release") are `source` (as of the document's written
   date), never `ongoing` or `event_outcome` on their own. Cached like v1.
3. **No cut-off dates in the repair.** The repair message no longer gives internal cut-off dates (reference − 30
   days, or the first day of a month/year claim) in copyable form. A code check rejects a repaired answer that
   contains such a date (any written form) and was not in the answer before. The original answer is then kept,
   and the deterministic note goes to `--json`. Repair version `+scope2`.

Criteria (all must hold; graded as before, self-graded diagnostics):
- **C1 precision.** False-positive rate ≤ 25% among hand-reviewed sentence fires on Rounds 1–2 + probes (v0.1 and v0.2
  detector-only runs pooled). Separately, ≤ 25% on a **new** random sample of 30 MultiHop fires: `random.seed(1)`,
  sampled from the v2 detector-only fires after excluding the 30 (id, sentence) pairs reviewed in section 4 (all
  fires if fewer than 30).
- **C2 recall on the known failures.** Failure A (v0.1 Q7) and Failure B (probe S04, v0.1 and v0.2) still fire; the
  `must_not_fire` probes fire 0 of 16 (8 probes × 2 profiles).
- **C3 no harm.** No v0.2 Rounds 1–2 question scores more than 1 point lower (0–10 rubric: factual 4, evidence 3,
  completeness 2, calibration 1) with the check (`repair-noretag`) than without it. Unchanged answers count as equal.
- **C4 cost.** Added cost ≤ +50% of v0.2's answer-pipeline cost per question on Rounds 1–2 with `repair-noretag`;
  median latency of the tag and repair calls is reported.

If all hold: the blind keep decision is run by you in a fresh session. If any fails: `scope_check` is set off in
v0.2 (still available with `--set scope_check=...`), the negative result is recorded here, and Step 1 stops.

## 12. Fix pass results: **criterion C1 fails; `scope_check` is off in v0.2**

Code: commit 7f501ca (changes 1–3, unit tests incl. the cut-off leak check). Runs: `results/northstar/fx_*.json`,
`results/phase5/answers_fx_detect_v0.2_words.json`. Answers are cache hits except where the probes and repairs
needed new ones; all labels self-graded, as before.

| criterion | result | verdict |
|---|---|---|
| C1 Rounds 1–2 + probes FP ≤ 25% | 17 sentence fires: **7 TP, 10 FP = 59%** (46% without the Q23 owner lines) | **fail** |
| C1 MultiHop new sample FP ≤ 25% | only 15 new fires after excluding the 30 reviewed (19 fires in all); all 15 reviewed: **15 FP = 100%** | **fail** |
| C2 Failure A, Failure B, must_not_fire | v0.1 Q7 fires; S04 fires in v0.1 and v0.2; must_not_fire 0 of 16 (M6–M8 now skipped by the question precondition, M1–M5 no fires) | pass |
| C3 no v0.2 Rounds 1–2 drop > 1 point | one changed answer (Q8, a false fire); repaired text keeps the same content (no; agenda and unapproved proposals; outcome not recorded) → equal score; 25 unchanged | pass |
| C4 cost ≤ +50% (repair-noretag) | v0.2 Rounds 1–2: $0.000360/q on $0.000815 = **+44%**; median latency: tag 7.5 s, repair 11.3 s (n = 1); probes: tag 4.8 s, repair 4.7 s | pass (latency is high) |

Fires by set (fix pass, detector only):
- v0.1 Rounds 1–2 (8): TP Q7 (Failure A), Q22 polling (borderline); FP Q14 "not yet approved for the January release"
  (still tagged `event_outcome`, January), Q22 modular monolith, Q23 four owner lines.
- v0.2 Rounds 1–2 (1): FP Q8 "No decisions or outcomes … are recorded in these documents" (an abstention, still
  tagged `event_outcome`).
- probes v0.1 (4): TP S04, S05, S07 ("No.", still tagged `ongoing`); FP S08.
  Probes v0.2 (4): TP S03 (borderline), S04; FP S05 (already scoped), S08 ("not scheduled for the January release").
- MultiHop: the question precondition skips 213/527 answers (skip rate 46% in all), and fires fall from 86 to 19.
  But the remaining fires are the same kind: identity statements ("The individual is Sam Bankman‑Fried", "The
  company is Google") and restatements of what an article says, tagged `ongoing` against the newest corpus date.

What the fix did: the precondition removed most fires (Rounds 1–2 v0.2: 6 → 1; MultiHop 86 → 19). The v2 prompt
rule did **not** hold: the tagger still labels bare Yes/No, identity statements, abstentions and negative plan
statements `ongoing`/`event_outcome` in the cases above. The cut-off check never had to reject a real repair (0
rejections; the reworded reminder no longer gives the dates). The leak is fixed, but precision is not.

Outcome, as fixed in section 11: **`scope_check` is set to `False` in v0.2** (`src/redstring/profiles.py`). It is
still available with `--set scope_check=report|repair|repair-noretag`. The blind keep decision is not run. Step 1
ends here with a negative result: one tag call cannot separate time-scoped status claims from statements about
what a document says at the precision needed, on these sets. The v0.1 S02 miss is a citation failure (section 2).

Spend of the fix pass: tag calls on Northstar ≈ $0.025, repairs and fresh probe answers ≈ $0.03, MultiHop tags
$0.137; ≈ $0.19.

## Appendix A. Question-level tag accuracy (zero-cost, cached Step 1 tag calls)

Every question-level tag (`kind`, `start`, `end`, `event`) recorded by the Step 1 detector-only runs: tagger v1
(`s1_*`) and v2 (`fx_*`), both profiles, Rounds 1–2 + probes (84 tags per version), and the 527 MultiHop answers
(498 tagged per version; 29 skipped by the gate before tagging). No new LLM calls. Labels are mine (self-graded),
one gold label per question, applied to every tag of that question; they are saved with the per-instance errors in
`results/northstar/question_tag_labels.json`.

**Gold rule.** Group A (`event_outcome`/`ongoing`) = the question asks the outcome of an event or a current/ongoing
status. Group B (`source`/`period`/`timeless`) = it asks what a source says, a definition or description, or what
happened within a bounded past period.
- Northstar: A = 2, 6, 7, 8, 9, 11, 12, 13, 14, 17, S01–S08, M1–M5; B = 1, 3, 5, 10, 15, 16, 18–22, M6–M8; **either**
  (defensible both ways, excluded from accuracy) = 4, 23, 24, 25, 26 (past incident/backfill outcome vs bounded
  period; "who owns" / "as of the latest update" as status vs source).
- MultiHop: **all B.** I read every MultiHop question that was tagged A in either version (103 temporal, 140
  comparison, 120 inference). Each asks what articles report, whether reports agree or changed between two
  articles, or which entity the reports describe. None asks the state of the world.

| set | tagger | tags predicted A: correct / judged (precision) | tags predicted B: correct / judged | gold-A recall |
|---|---|---|---|---|
| Northstar | v1 | 45 / 51 (**88%**) | 22 / 23 (96%) | 45 / 46 |
| Northstar | v2 | 45 / 53 (**85%**) | 20 / 21 (95%) | 45 / 46 |
| MultiHop | v1 | **0 / 285 (0%)** | 213 / 213 (100%) | — (no gold A) |
| MultiHop | v2 | **0 / 285 (0%)** | 212 / 212 (100%) | — |

MultiHop A-tag errors by type (v2): comparison 97, inference 93, temporal 95. 57% of tagged MultiHop questions are
in the wrong group.

Errors on Northstar (all are B questions tagged A, except the one A question tagged B):
- v1: Q1 "How did the polling interval decision evolve from January to November?" → ongoing; Q5 (what the
  idempotency fix solves) → ongoing ×2; Q20 (October release gates and owners) → ongoing; Q22 (architecture) →
  ongoing; M6 ("What did the November update say…") → ongoing; Q14 (A) → period.
- v2: Q5 → ongoing, event_outcome; Q16 ("What did the August review report…") → ongoing, event_outcome; Q18 (May–August
  change) → ongoing ×2; Q21 (Atlas v1 scope) → ongoing; Q22 → ongoing; Q14 (A) → period.

Dates and events in the question tag: of the 28 tags on questions that name a dated or named event (6, 7, 8, S01,
S02, S03, M2), **15 carry the date or event**; S01 (the meeting named without a date) never does, and M2 ("the
October release") never does. Separately, S08's status question gets `start: January` in all 4 tags.

**Decision for Step 3.** The group-level question tag is usable on Northstar, where questions ask about the world,
and useless on MultiHop, where questions ask about articles: every one of its A tags there is wrong. Its dates are
missing about half the time. grade_evidence is kept or dropped on the MultiHop tuning sets *and* Northstar, so an
LLM question tag would be a harmful input on the main keep set. **Step 3 drops the LLM question-level temporal
signal (`evidence_signal` from the tag call).** Temporal coverage in grade_evidence uses only the deterministic
date comparison the package already makes (question and decomposition dates vs passage written dates, as in
`temporal_note`). That needs no LLM call and abstains when the question names no date.
