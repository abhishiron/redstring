# Phase 5 Round 3: sealed held-out test, v0.1 vs v0.2

Date: 2026-12-06. Outcome: **v0.1 stays the default.** The v0.2 fixes ship as the opt-in profile `--profile v0.2`.

## 1. Method

- **Sealed set.** 15 Round 3 questions (R3-01 to R3-15), with expected answers, gold evidence and a fail rule per
  question. They were written before Phase 5 and kept sealed while v0.2 was built. The set was unsealed only after
  v0.2 was frozen (tag `v0.2-candidate`, commit `8f305cc`). Its folder was then checked against
  `round3_sealed.sha256.txt` (design section 9). That hash file is kept with the sealed set, outside this repository.
  The SHA-256 hashes it records are:

  | File | SHA-256 | Recorded |
  |------|---------|----------|
  | `round3_questions.md` | `15DF4CC8674AD22F5AB7B0AF6D312A49FC098CC33D8612AABAE4819E2ECA9AFE` | 6 Dec 2026, before any Phase 5 fix; re-verified before the runs |
  | `questions.json` | `D4DF986375E8C482F860DA993F2B1480D6044575A80E88713319BFA0DDEFF36C` | 6 Dec 2026 |
  | `expected.json` | `EB1943401D98A06191E6C8794DF40394ED880041A27A5A547566F150ED975F21` | 6 Dec 2026 |

  `questions.json` and `expected.json` split `round3_questions.md` into the two JSON files that
  `research.grading package` reads. The hash file notes that corrections to the expected answers for R3-02 and R3-11
  were applied in `expected.json` only, so `round3_questions.md` still holds the original wording for those two.
  The R3-11 correction was made before any Round 3 run. Timing, all IST on 6 Dec 2026:
  - `expected.json` was last written at 21:19.
  - The Round 3 runs started after 21:21. The first attempt failed with `ModuleNotFoundError` before producing any
    answers. The runs finished by about 21:37.
  - The run files record only their date (`"date": "2026-12-06"`), not a start time.
  - The LLM cache (`.redstring/cache`) has no entries written between 21:19 and 21:21. Its 60 new entries are dated
    21:22–21:25, consistent with 15 questions × 2 calls × 2 profiles, all answered fresh (`cached: false` in both
    run files).
  - The 21:53 times on `r3_v0.1.json` and the package files come from the later `git switch main` rewriting the
    files, not from the runs.

  The correction only removed an invalid reason for the caveat: the
  "baseline measurement was incomplete" line in `06_mar_pilot_update.md` refers to coordination time, not status
  updates. The original and corrected expected answers both say the 71% and 74% figures are not directly comparable.
  v0.2's "directly comparable" claim is therefore wrong under either version.
- **Same corpus, same model, both versions.** Both runs use the 26-document Northstar corpus (sha256
  `de81982c…10eff9f`, 53 chunks) and the same index. Model: W&B `openai/gpt-oss-120b` at temperature 0. Both runs
  were made from commit `8f305cc`: `results/northstar/r3_v0.1.json` (`--profile v0.1`) and
  `results/northstar/r3_v0.2.json` (`--profile v0.2`).
- **Blind pairs.** `python -m research.grading package --seed 7` shows the two answers to each question as X and Y,
  randomised per question (v0.2 was X on 6 of 15 questions). The package includes the question, the expected answer,
  the gold evidence, the fail rule and the passages each answer cited. The key (`key.json`) was kept in a separate
  folder.
- **Fresh grader.** A new Claude Code session that had not seen the build work graded the pairs. It used the Round 2
  rubric: factual 0–4, evidence 0–3, completeness 0–2, calibration 0–1 (score 0–10, pass ≥ 8), plus a preference
  per pair. Its grades were saved to `grades.json` before the key was opened. The grading session was opened fresh
  after v0.2 was built and had no part in building it. The same session continued afterwards to unblind the grades
  and write up these results. The unblinded result is in
  `results/northstar/round3_package/unblinded.json`.
- **Pre-set rule** (design section 13, written before Round 3 ran). v0.2 becomes the default only if all three of
  these hold:
  1. v0.2 is preferred on more questions than v0.1;
  2. v0.2's mean score is at least v0.1's;
  3. no question's v0.2 score is 3 or more points below its v0.1 score.

## 2. Results

|                        | v0.1 | v0.2 |
|------------------------|------|------|
| mean score (0–10)      | 8.27 | 8.53 |
| pass (≥ 8)             | 12/15 | 13/15 |
| preferred              | 5    | 5    |
| ties                   | 5    | 5    |
| factual (mean, 0–4)    | 3.47 | 3.73 |
| evidence (mean, 0–3)   | 2.67 | 2.67 |
| completeness (0–2)     | 1.27 | 1.27 |
| calibration (0–1)      | 0.87 | 0.87 |

Per question (Δ = v0.2 − v0.1):

| ID | Question (short) | v0.1 | v0.2 | Δ | Preferred |
|----|------------------|-----:|-----:|--:|-----------|
| R3-01 | 2 Dec meeting: was the 60 s default kept? | 7 | 9 | +2 | v0.2 |
| R3-02 | Harborline 30 s: request, approval, days between | 8 | 9 | +1 | v0.2 |
| R3-03 | Needs attention / Resolved filter: latest status | 4 | 9 | **+5** | v0.2 |
| R3-04 | Predictive ETA: latest status | 9 | 9 | 0 | v0.1 |
| R3-05 | Internal stale alerts generally available? | 8 | 8 | 0 | v0.1 |
| R3-06 | Did the pilot use real Harborline data? | 5 | 5 | 0 | tie |
| R3-07 | SMS to real customers: whose approval, recorded? | 8 | 9 | +1 | v0.2 |
| R3-08 | Why analytics-only deduplication was rejected | 10 | 10 | 0 | tie |
| R3-09 | Flag resolution time and reopening | 10 | 10 | 0 | tie |
| R3-10 | Support tickets after "Update overdue" | 10 | 10 | 0 | tie |
| R3-11 | CSV import speed-up; 71% vs 74% comparable? | 9 | 4 | **−5** | v0.1 |
| R3-12 | Pilot drivers vs target customer | 8 | 9 | +1 | v0.2 |
| R3-13 | Core workstream owners | 10 | 10 | 0 | tie |
| R3-14 | Release ops / rollback owners | 10 | 10 | 0 | tie |
| R3-15 | 5-minute stale threshold: origin and changes | 9 | 9 | 0 | v0.1 |

Two questions differ by 3 or more points:

- **R3-03, v0.1 is 5 points below v0.2.** v0.1 stopped at the June approval (D-022), which is this question's fail
  rule. It also called the filter "a controlled-test feature", wording that belongs to D-021. v0.2 reached the
  October release scope.
- **R3-11, v0.2 is 5 points below v0.1.** v0.2 said the March 71% figure "can be compared directly" with the 74% May
  status-coverage baseline. The two figures cover different periods and the March data was synthetic, so they are not
  directly comparable. v0.1 gave the right caveat.

## 3. Outcome

**v0.1 stays the default.** Two of the three pre-set conditions fail:

1. Preference is 5 to 5, so v0.2 is not preferred on more questions.
2. Mean score passes: 8.53 vs 8.27.
3. No-regression fails: on R3-11, v0.2 scores 5 points below v0.1.

Following the rule, the v0.2 fixes ship as options: `redstring ask "..." --profile v0.2`, with `--set KEY=VALUE` to
change one setting. The README documents them with these results.

## 4. What v0.2 improved, and what it did not

Improved:

- **Citations (automatic check).** On Round 3, v0.2 leaves no sentence uncited. v0.1 leaves 7 of 38 uncited. Among
  cited sentences, unsupported ones fell from 3 of 31 (v0.1) to 1 of 25 (v0.2). The graders'
  evidence score did not move (2.67 for both), so the gain is in coverage the word check can see, not in a
  difference the grader scored.
- **Abstention on the 2 December question (R3-01).** The temporal note fired: the question's date is later than every
  passage. v0.2 said the meeting's outcome is not recorded and gave the last documented default, 60 s on 18 Nov,
  citing both the update and the draft. v0.1 also did not claim an outcome, but it attributed the "no decisions yet"
  line to the planning draft (score 7, below pass).
- **Fact recall.** On the 527 MultiHop-RAG tuning questions at 2,000 tokens, v0.2's by-document context order raised
  fact recall from 49.7% to 54.5% (+4.9 points, 95% CI +3.6 to +6.1; `results/phase5/tuning_fact_recall.json`). On
  Round 3 the graders' mean factual score is 3.73 vs 3.47.

Not shown:

- **Answer quality on held-out questions.** With 15 questions the two versions cannot be told apart. Preferences
  split 5/5/5, the mean differs by 0.27 points, and per-question scores move 5 up and 2 down (sign test p ≈ 0.45).
  The two large differences (R3-03, R3-11) go in opposite directions.
- Cost and latency rise: $0.00073 vs $0.00061 per question; model time 4.0 s vs 3.1 s per question.

## 5. Spot-check of the grading

Pairs 12, 14 and 15 (R3-11, R3-03, R3-06) were re-graded by hand.

- The reviewer's preferences matched the grader on all three.
- On pair 14 (R3-03) the reviewer gave the losing answer (v0.1) a higher score than the grader did. That answer meets
  the pair's fail rule: it stops at the June approval and calls D-022 "a controlled-test feature". Against that rule
  the grader's score is correct.

The spot-check does not change the outcome.

## 6. Shared failure: inference from missing later evidence (next round's main target)

In R3-06 (pair 15), both versions said outright that the pilot never used Harborline's real data. The documents
show synthetic data only in February (D-016) and March (1,840 synthetic records, legal review incomplete). No later
document records whether the review completed or what data was used after that. Both versions scored 5 and failed.

This is the same pattern as the 2 December question: concluding what happened after the evidence ends from documents
that predate it. v0.2 handles that pattern only when the question names a date. On R3-01 the date note said the date
is later than every passage. R3-06 names no date, so the note gave only the passages' date span (to 22 Sep) and the
collection's latest date (28 Nov), and the model treated "not seen" as "never".

Next round's main target: an answer rule (or a note that does not depend on dates) for questions about whether
something has or has not happened. Such answers should state the last documented state and its date, and should not
claim "never" or "not since". Second target: the R3-11 comparability regression in v0.2.
