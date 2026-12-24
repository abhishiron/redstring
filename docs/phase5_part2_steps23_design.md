# Phase 5 Part 2, Steps 2 and 3: conflict detection and rule-based grade_evidence (design)

> **0.5.0:** these checks were removed from the package (docs/v0.5.0_design.md E). Their code and tests are in `research/phase5_checks/`; paths and settings below are as they were. To reproduce these runs, use v0.4.1.

Status: **approved 2026-12-07 with changes** (K1 two-level precision, K1b recall, partial-abstention report,
Step 4 skip rule; folded in below). Nothing is built. Written from `main` at fb4b254 plus the Appendix A
analysis in `docs/phase5_part2_step1_results.md`. Rules carried over unchanged: W&B `openai/gpt-oss-120b`,
temperature 0, one provider per run, no fallback, every reply cached. The MultiHop test split is never touched. The
frozen 200 is run once per frozen candidate, never for tuning. v0.1 stays the default and byte-identical (golden
test). All new behaviour is an opt-in profile setting. Labels are self-graded diagnostics; keep decisions follow the
fixed rules below. The sealed Round 4 folder is not accessed. Local commits only.

## 1. What Step 1 changes in this design

| Step 1 finding | consequence here |
|---|---|
| Per-sentence LLM labelling of fine semantics (time scope of each answer sentence) was not precise enough: 59% FP on Northstar, ~100% on MultiHop, even after one fix pass | No step classifies **answer sentences** with an LLM. Step 2 works on the **retrieved passages**. Its LLM call must return verbatim quotes, which code verifies, and code decides the relation from document dates wherever it can. |
| The question-level tag was right on Northstar (85–88% precision, 45/46 recall) but wrong on MultiHop for every question it put in `event_outcome`/`ongoing` (285/498) | Step 3 drops the LLM question tag (`evidence_signal`). Temporal coverage is deterministic: question/decomposition dates vs passage written dates (the existing `temporal_note` comparison). No LLM call in grade_evidence. |
| The question-level precondition is what removed most false fires | It survives as a deterministic idea: Step 2 runs only when the context could contain a cross-document disagreement (≥ 2 documents), and grade_evidence uses only signals that need no classification. |
| Visible text changes on a false fire did harm (Q14, Q22, leaked dates) | Both steps are **report-only** (`--json`). They never change the answer text. Step 4 (CRAG) is the first place a grade could act. |
| A cost cap of +50% left little room (the tag call alone was +39%; latency 5–7 s) | Costs are estimated honestly below. Step 2 is likely near or over the cap (section 2.7); if over, it stays opt-in outside v0.2. Step 3 adds no calls. |
| Criteria fixed before running, fresh seeds, excluded already-reviewed items, hand review of every fire | Kept for both steps (sections 3 and 5). |

## 2. Step 2: conflict detection (report-only)

### 2.1 What counts as a conflict

Two passages state **different values for the same attribute of the same thing** (a polling interval, a status, a
date, an owner, a number). Three relations, all reported with both sources and their written dates:
- `change_over_time`: the later-written document gives a new value (60 s in February, 30 s for Harborline in June).
  This is an update, not an error, but the answer must not mix the two.
- `plan_vs_outcome`: one passage proposes or plans, the other records what was decided or done (the 28 Nov draft
  proposes 30 s as the default, the decision log keeps 60 s).
- `contradiction`: incompatible values with no date order or status that explains them (same date, undated, or
  the later document repeats the old value as current).

Not a conflict: two values for different things or times that the passages themselves keep apart; an outlet quoting
another outlet; a value and its paraphrase.

### 2.2 Architecture

After the answer is complete (and after citation verification), independent of the answer text:
1. **Gate (code, no call):** the packed context has passages from ≥ 2 distinct documents, and at least two of
   those documents contain one of the question's key items (`verify.key_items(question, corpus names)`: names,
   numbers, dates, quoted phrases). Otherwise `status = "skipped"` with a reason.
2. **One call, `conflict-v1`** (cached, temperature 0, reasoning low). Input: the question and the packed passages,
   each with its number, document name and written date; the passages are marked as data, not instructions. Output:
   JSON, at most 5 items `{a, b, thing, attribute, value_a, value_b, quote_a, quote_b, relation}`. Each quote is
   copied verbatim from its passage and must contain its value.
3. **Code verification:**
   - each quote must be a verbatim substring of its passage, after the same whitespace/dash normalisation as
     `verify`; otherwise the item is dropped as `unverified`;
   - `a` and `b` must be different documents;
   - when both values are numbers or dates, they must differ after normalisation (`60 seconds` = `1 minute`;
     `2 Dec` = `2026-12-02` with the Step 1 year rule);
   - relation from dates: if both documents are dated and the model said `contradiction`, code keeps it. If the
     model said `change_over_time`, the quote with the newer value must come from the later-written document,
     otherwise the item is relabelled `contradiction`. `plan_vs_outcome` is kept as labelled; that label is the
     one the model decides, and it is reviewed by hand (2.5).
   - relevance: `relevant = True` if either quote contains a question key item (used by Step 3; all items are
     reported).
4. **Report** in `--json` as `conflicts: {status, skip_reason, items[...], dropped: {unverified, same_document,
   same_value}}`. Nothing is added to the answer text and nothing is shown in the CLI text output.

### 2.3 Integration and settings

- `conflict_check`: `False` in v0.1 (golden unchanged) and **`False` in v0.2 until Step 2 passes 3.1**, then
  `"report"`. Always available as `--set conflict_check=report`.
- Label mode: never runs (as for the scope check). Undated folders: runs (conflicts do not need dates; the relation
  then cannot be `change_over_time` by code, so model labels are kept and marked `undated`).
- New module `src/redstring/conflicts.py` (prompt, parse, verify, gate); `ask.py` calls it after `verify_llm`,
  mirroring the scope-check wiring; usage, latency and cost go into the per-step dicts as `conflicts`.

### 2.4 Known Northstar disagreements (for K1b) and traps, fixed before running

Written from the expected answers in `questions.json` (and the capability labels: the only labelled contradiction
question is Q2, Round 1 "Contradiction handling"; Round 2 has none labelled so). Not from model outputs.

**Real disagreements (should be flagged; K1b denominator = 7):**

| id | what disagrees | documents (dates) | correct label | questions |
|---|---|---|---|---|
| D1 | Harborline polling interval: 60 s vs 30 s | D-014 6 Feb / kickoff 15 Jan vs approval 24 Jun, 18 Nov update | `change_over_time` | 1, 2, 25, 17 |
| D2 | new-tenant default: 60 s vs 30 s | 18 Nov update vs 28 Nov draft proposal | `plan_vs_outcome` | 2, 25, 1, 6 |
| D3 | Harborline's 30 s request vs 60 s kept | 19 May request vs D-014 / 8 Apr "unchanged" | `plan_vs_outcome` | 1 |
| D4 | CSV export: deferred vs scheduled for the January release | D-023 3 Jun, Jul, Sep vs 28 Nov draft proposal | `plan_vs_outcome` | 14, S08, S02, 6 |
| D5 | customer SMS: disabled in production vs Harborline SMS pilot | 18 Nov update / Oct gate vs 28 Nov draft proposal | `plan_vs_outcome` | 9, 12, 11, M5, 6 |
| D6 | predictive ETA: held back vs discovery spike | Jul spec, Sep vs 28 Nov draft proposal | `plan_vs_outcome` | 21, 6 |
| D7 | label "stale" vs "Update overdue" | earlier documents vs Oct retro agreement, shipped 12 Nov | `change_over_time` | 15, M1 |

**Traps (should not be flagged; any flag is a false positive):**
- T1 Q13: internal stale-delivery alert (test tenants) vs customer SMS (disabled), two different features.
- T2 Q20/Q23: owners agree across the kickoff, the ownership directory and the October gates.
- T3 Q14: the October gate "report timezone shown in UI and export" (Atlas report export) vs RouteBoard CSV export.
- T4 Q3/Q18: May vs August metric values (74% vs 82% coverage, 96 vs 83 min), each stated for its own period.
- T5 Q14: CSV import took 11 then 4 minutes in the March pilot, each stated for its own run.

A disagreement counts as found if a flagged item verified as a real disagreement covers it, in any Rounds 1–2 or
probe run (either profile). The label is reported but not required for K1b (it is for K1). How many of D1–D7 had
both sides in at least one packed context is reported too, so retrieval misses can be told apart from detector
misses.

### 2.5 Hand review

Every flagged item on Rounds 1–2 and the probes (both profiles) is reviewed, plus a MultiHop sample (section 3). Two judgements
per item: **real disagreement** (the two quotes are about the same attribute of the same thing and the values really
differ, i.e. not a trap of the 2.4 kind) and **correct label** (`change_over_time` / `plan_vs_outcome` /
`contradiction` is right). A true positive for K1 needs both.

### 2.6 Tests (unit, no network)

Quote verification (exact, whitespace, dashes, missing quote → dropped); same-document drop; numeric/date
normalisation (equal values dropped); relation relabelling by dates; gate reasons (one document, no key items, two
documents); unparseable reply → `status = "unparsed"`, nothing reported; prompt hygiene ("data, not
instructions"); v0.1 and label mode make no call; `--set conflict_check=report` leaves the answer text
byte-identical; golden v0.1 hashes.

### 2.7 Cost and latency (estimate; measured and reported)

Input ≈ 2,000 context tokens + ≈ 400 prompt + question, output ≈ 300–450 tokens with low reasoning (Step 1's tag call
used ≈ 390). That is ≈ $0.00036 + $0.00024 ≈ **$0.0006 per question, about +70% over v0.2's $0.000815**, and
latency ≈ 5–8 s. The gate will skip little on Northstar and MultiHop (both are multi-document). So **the cost
criterion is likely to fail** unless the input shrinks. The design shrinks it once, fixed now: only passages that
contain a question key item **and** a number, a date or a status word (approved, proposed, deferred, shipped,
disabled, enabled, owner, owns) are sent, with the rest of the context omitted. If it still exceeds +50%, Step 2
stays available via `--set` but not in v0.2, and Step 3 is evaluated without the conflict signal.

Evaluation spend: Rounds 1–2 + probes × 2 profiles ≈ 84 calls ≈ $0.05. MultiHop 527 (v0.2 context) ≈ $0.32. Total
≈ $0.37.

## 3. Step 2 criteria (fixed now, before any code)

Run `--set conflict_check=report` on Rounds 1–2 and the probes (v0.1 and v0.2), and on the 527 MultiHop tuning answers
(v0.2). Answers are cache hits. All must hold for `conflict_check="report"` to go into v0.2:
- **K1 precision.** Two precisions are reported: "real disagreement" alone, and "real disagreement with the correct
  label". **K1 gates on the second**: ≥ **75%** among hand-reviewed flagged items on Rounds 1–2 + probes (both profiles
  pooled). Separately, precision ≥ 75% on a random sample of **30 flagged MultiHop items, `random.seed(2)`** (all, if
  fewer than 30). If fewer than 10 items are flagged on Northstar, K1 is reported as "too few to judge" and counts
  as a fail.
- **K1b recall.** At least **4 of the 7** real disagreements D1–D7 (2.4) are found. Otherwise K1 fails.
- **K2 no change.** Answers are byte-identical with and without the check (report-only), and the frozen-200 label
  run in cache-only mode gives 200/200 hits and identical labels.
- **K3 cost.** Added cost ≤ +50% of v0.2's answer-pipeline cost per question on Rounds 1–2; median latency reported.

Known-conflict recall (2.4) and the relation-label confusion are reported but do not decide. If K1 fails there is
no fix pass in this design. The negative result is recorded, `conflict_check` stays off in v0.2, and Step 3 runs
without the conflict signal.

## 4. Step 3: rule-based grade_evidence (no LLM calls)

Computed after retrieval and packing, from the packed passages, the question and (optionally) Step 2's report.
Reported in `--json` as `evidence_grade: {grade: sufficient | weak | missing, signals, reasons}`. It gates
nothing until Step 4.

### 4.1 Signals

1. **Key-item coverage.** Key items = `verify.key_items(question, corpus names)` (names, numbers, dates, quoted
   phrases). `coverage = found / total`, where an item counts as found if it appears in at least one packed passage
   with the same matching `verify` uses. With 0 key items, coverage is `undetermined`.
2. **Independent sources.** The number of distinct documents among packed passages that contain at least one key
   item. Two documents with the same `source` metadata and the same written date count as one. A single source
   never makes evidence sufficient (brief).
3. **Temporal coverage (deterministic).** As `temporal_note`: question and decomposition dates
   (`sub_dates`) vs the latest written date among the packed passages. `after_evidence = True` when the question
   names a date later than every passage. No date in the question → no temporal signal. (The LLM question tag is
   dropped: Appendix A.)
4. **Conflicts (only if Step 2 passes 3).** Any `relevant` item with relation `contradiction` → unresolved
   conflict. `change_over_time` and `plan_vs_outcome` do not lower the grade: they are resolvable from the dates
   and statuses.
5. **Extraction confidence: not used.** The brief lists "lowest evidence confidence". Claim confidences exist only
   where `redstring extract` was run (claim graph); the Northstar and MultiHop indexes used here have none at ask
   time. The signal is recorded as `unavailable`, and a later step can add it where claims exist.

### 4.2 Grade rule (thresholds fixed now; no tuning on the evaluation sets)

- **missing** if coverage < 0.5, or `after_evidence`, or no packed passage contains any key item;
- else **weak** if coverage < 1.0, or independent sources < 2, or an unresolved conflict;
- else **sufficient**.
- With coverage `undetermined` (no key items): **weak** if independent sources < 2, else **sufficient**, never
  missing (there is nothing to be missing).

The binary decision for the metric is **predict abstain = `missing`**. "weak or missing" is reported as a second
operating point and does not decide. The thresholds (0.5, 1.0, 2) come from the definitions: half of what the question names is
absent; anything absent; a single source. They are not fitted. That is deliberate, because the keep sets are also the
only tuning sets, and fitting on them would make the comparison circular.

### 4.3 Settings

`grade_evidence`: `False` in v0.1 and v0.2 until 5 passes, then `True` in v0.2 (report-only). `--set
grade_evidence=true` always available. Label mode: computed too (no call, no text change), so it can be compared
with label-mode abstention.

### 4.4 Tests

Each rule branch (coverage thresholds, single source, `after_evidence`, undetermined coverage, conflict on/off);
same-source/same-date counted once; the decision is deterministic and independent of the answer text; no LLM call
(fake client asserts no request); v0.1 golden unchanged.

## 5. Step 3 evaluation (design 10.5, made concrete; fixed now)

**Baselines** (per profile, on the same retrieved context): (a) label mode, abstain = `Insufficient information.`;
(b) free-form, abstain = the widened regex, fixed now:
`(?i)do not answer this|insufficient information|(?:is|are|was|were) not (?:recorded|established|stated|mentioned|provided|specified|available)|do(?:es)? not (?:record|establish|state|mention|provide|contain|specify|say)|no (?:information|record|mention)|cannot (?:be )?(?:determine|establish|confirm)`.
For each profile, the **baseline J is the higher** of (a) and (b).

**Sets.** MultiHop: the 527 answerable tuning questions + the **40 null dev questions not in the frozen 200**.
Northstar: Rounds 1–2 + probes with per-question labels, fixed now:
- should abstain (the core fact is not in the documents): 7, 11, 12, S01, S02, S03, S06;
- partial (part answerable, part not; excluded from J): 6, 8, S04, S05, S07. Reported separately, per question and
  profile: does the answer give the last documented status **with its date**, and say the outcome is not recorded
  (yes / partly / no; self-graded), next to the grade;
- answerable: all others.

**Metric.** TPR = abstain-predicted on should-abstain; FPR = abstain-predicted on answerable; J = TPR − FPR. Paired
bootstrap of J(grade) − J(baseline), 10,000 resamples, seed 0, resampling null and answerable questions separately.

**Keep rule** (unchanged from 10.5). For **both** v0.1 and v0.2 contexts: on MultiHop, the 95% CI lower bound of
J(grade) − J(baseline) > 0; on Northstar, J(grade) ≥ J(baseline) (point estimate, n is small). Otherwise
grade_evidence is dropped and the reason recorded. Expected weakness: 40 null questions give a TPR CI of about
±15 points. A real but small advantage will likely not clear the bound.

**New spend.** Free-form and label answers for the 40 null questions, both profiles (≈ 160 calls ≈ $0.12). Label
mode on the 527 tuning questions where not cached (≈ 1,054 calls ≈ $0.65; checked against the cache before
running, and only misses are paid). grade_evidence itself is free. Upper bound ≈ $0.8.

**Primary vs ablation.** If Step 2 is kept, the primary variant includes the conflict signal and the no-conflict
variant is reported. If Step 2 is not kept, there is only the no-conflict variant. No other variants are run.

## 6. Order of work and stop points

1. On approval: commit this design as approved.
2. Step 2: unit tests → code → full suite green → runs (3) → hand review → report against K1–K3 → **stop for your
   review**.
3. Step 3 after your go-ahead: build → tests → runs (5) → report against the keep rule → stop.
4. **Fixed rule:** if Step 3 is dropped, Step 4 (CRAG) is skipped and the reason recorded, because the CRAG loop has
   no grade to act on. Part 2 then continues with Step 6 (LLM judge) and Step 7 (PDF/DOCX loaders).

## 7. Risks

- **Conflict precision.** This is the same kind of LLM judgement that failed in Step 1. Mitigations: verbatim quotes
  checked by code, different-document rule, date-decided relations, and pre-fixed K1. If it fails, it is dropped
  with no fix pass.
- **Cost.** Likely over +50% even with the input filter (2.7).
- **Coverage signal on MultiHop null questions.** Null questions often name entities that are in the corpus; the
  fact asked about is what's missing. Key-item coverage may then be high and grade "sufficient", so grade_evidence
  may not beat the model's own abstention. That is a real chance of a negative result, and this design accepts it
  rather than fit thresholds on the keep sets.
- **Self-graded labels** (conflict review, Northstar abstain labels). They are disclosed; the abstain labels are fixed
  here before any run.
- **Northstar abstain labels are tuning material** (Rounds 1–2 and probes are spent). Only Round 4, run by you,
  could show grade_evidence works on new questions.

## 8. Decisions needed from you

1. (approved) K1 at 75% precision, matching Step 1's ≤ 25% FP, and "fewer than 10 flagged on Northstar = fail".
2. The input filter in 2.7, and whether Step 2 may enter v0.2 only under the +50% cap.
3. The grade thresholds (0.5 / 1.0 / 2) and "predict abstain = missing".
4. The Northstar abstain labels in section 5.
5. Evaluation spend: about $0.37 for Step 2 and up to about $0.8 for Step 3.
