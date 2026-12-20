# Phase 7 results: final evaluation on the held-out MultiHop-RAG test split

Design: [docs/phase7_design.md](phase7_design.md) (approved 2026-12-20 with the owner's answers and three changes,
sections 13–14 there). Every rule, metric, hypothesis and predicted range below was fixed there before the test split
was loaded. Status: **done 2026-12-20.** Run once at frozen commit **`0513cf8`**. Nothing was changed or rerun after it.

## Setup

- **Questions:** the 1,789 held-out test questions: 599 comparison, 571 inference, 408 temporal and 211 null. The
  runner checked these counts when it loaded the split. The test split was loaded once, by
  `python -m research.phase7 run --split test`.
- **Host:** every call went through the Hugging Face router (`custom` provider) to
  `openai/gpt-oss-120b:amazon-bedrock`, temperature 0, `reasoning_effort` low, no fallback. 0 errors, 0 retries
  needed, one backend model throughout.
- **Systems:** CB (closed-book), VEC (plain vector RAG, k = 12, 2,000 tokens) and ASK (`ask` v0.1 in label mode,
  decompose prompt v2) ran **3 times each**. Each run used its own cache directory, so the runs are real reruns, not
  cache hits. V02 (`ask` profile v0.2), C1 (the Step C search agent) and ORC (the gold evidence given directly) ran
  **once** each.
- **Scoring:** normalised exact match on the label. An unparseable reply counts as wrong. No LLM judge.
- **CIs:** 95% bootstrap, 10,000 resamples of questions, seed 0. Each question's score is its mean correctness over
  the runs.
- **Overall** = accuracy on the test split's natural mix of question types. This is the test headline. **Type
  average** = the mean of the four type accuracies. All comparisons with dev numbers use the type average only (the
  dev 200 had 50 questions per type).

**Spend:** $10.67 counted against the $12 cap (dev check $0.28, test $10.40). Calls were counted at $0.20 / $0.80 per
million input / output tokens, a third above list price. At list price that is about $8.0. Cost projection after r1
of the main rows: $11.01 projected, under the cap, so the run continued automatically
(`results/phase7_projection.json`).

**Dev check** (`results/phase7_dev_check.json`, before the freeze): ASK and C1 were replayed on the dev 200 from the
existing caches, in cache-only mode. Both got 200 / 200 cache hits and 200 / 200 labels identical to their Phase 5 /
Phase 6 runs on this host. So the Phase 7 runner sends exactly the same requests as the evaluated systems.

## Main results (test split)

| system | runs | overall | type average | comparison | inference | temporal | null | false refusals | $ / question |
|---|---|---|---|---|---|---|---|---|---|
| closed-book | 3 | 49.4% (47.3–51.5) | 48.3% (46.1–50.5) | 29.7% | 79.2% | 38.6% | 45.8% | 34.6% | $0.00007 |
| vector RAG | 3 | 68.0% (65.9–70.1) | 69.6% (67.6–71.6) | 48.5% | 91.9% | 55.7% | 82.5% | 21.1% | $0.00035 |
| **`ask` v0.1** | 3 | **82.2% (80.5–83.8)** | **81.8% (80.1–83.5)** | **77.1%** | **93.1%** | **73.9%** | **83.3%** | **3.5%** | $0.00056 |
| `ask` v0.2 | 1 | 83.0% (81.2–84.7) | 83.0% (81.1–84.8) | 77.3% | 93.5% | 74.8% | 86.3% | 3.3% | $0.00056 |
| C1 search agent | 1 | 70.5% (68.4–72.7) | 65.2% (62.8–67.5) | 65.6% | 93.0% | 62.3% | 39.8% | 10.3% | $0.00077 |
| oracle evidence (answerable only) | 1 | 87.1% (85.4–88.8) | – | 86.3% | 96.3% | 75.5% | – | 2.3% | $0.00010 |

Per-type 95% CIs (main rows):

| system | comparison | inference | temporal | null |
|---|---|---|---|---|
| closed-book | 26.4–33.1 | 76.0–82.1 | 34.3–42.9 | 40.0–51.8 |
| vector RAG | 44.6–52.4 | 89.8–94.0 | 51.1–60.2 | 77.6–87.2 |
| `ask` v0.1 | 73.9–80.2 | 91.1–94.8 | 70.0–77.6 | 78.7–87.7 |
| `ask` v0.2 | 74.0–80.6 | 91.4–95.4 | 70.3–78.9 | 81.5–91.0 |
| C1 | 61.8–69.4 | 90.9–94.9 | 57.4–66.9 | 33.2–46.4 |
| oracle | 83.5–89.0 | 94.7–97.7 | 71.3–79.7 | – |

Majority baseline (always the type's most common gold label): every null question is "Insufficient information.",
so the null majority baseline is 100%.

## Hypotheses (section 8 of the design)

| id | hypothesis | observed | verdict |
|---|---|---|---|
| H1 | ASK beats VEC overall | +14.2 points (CI +12.3 to +16.1); McNemar r1 327 / 71, r2 324 / 81, r3 334 / 71, every p < 1e-34 | **confirmed** |
| H2 | ASK beats VEC on comparison (α = 0.025) | +28.7 (+24.6 to +32.6); 195 / 22, 195 / 31, 202 / 24, every p < 1e-29 | **confirmed** |
| H3 | ASK beats VEC on temporal (α = 0.025) | +18.2 (+14.0 to +22.5); 97 / 24, 96 / 21, 93 / 18, every p < 1e-10 | **confirmed** |
| H4 | ASK's null accuracy is above C1's (each ASK run vs C1's single run) | 83.3% vs 39.8%, +43.4 (+36.3 to +50.6); 99 / 7, 98 / 6, 97 / 6, every p < 1e-21 | **confirmed** |

McNemar counts are given as "only ASK right / only the other system right", for each run pair.

## Predicted ranges (written before the run)

| system | overall | comparison | inference | temporal | null |
|---|---|---|---|---|---|
| CB | 49.4 in 44–56 | 29.7 in 15–35 | **79.2, below 80–93** | 38.6 in 25–42 | **45.8, below 50–70** |
| VEC | 68.0 in 61–72 | 48.5 in 40–58 | 91.9 in 90–98 | **55.7, above 33–50** | 82.5 in 80–95 |
| ASK | 82.2 in 80–89 | 77.1 in 65–82 | 93.1 in 92–99 | 73.9 in 70–87 | 83.3 in 80–94 |
| V02 | 83.0 in 80–89; +0.7 vs ASK, within ±3 | | | | |
| C1 | 70.5 in 64–77 | 65.6 in 52–70 | 93.0 in 88–98 | 62.3 in 55–75 | **39.8, below 40–65** |
| ORC | answerable 87.1 in 85–97 | | | | |

18 of 22 ranges hold. The four misses: closed-book did slightly worse on inference and null than on dev; vector RAG
did better on temporal than on dev (dev 40–44%); C1's null accuracy fell 0.2 points below its range.

Descriptive predictions:
- ASK ≈ VEC on inference within ±4 points: +1.1. **Held.**
- ASK beats C1 overall by 8–20 points: +11.7. **Held.**
- ASK − VEC above 0 on the questions closed-book gets wrong: +19.0. **Held.**
- Run-to-run spread under 2 points overall: SD 0.06–0.63. **Held.**
- Retrieval misses are the largest category of ASK errors on comparison and temporal: **did not hold.** Reasoning /
  answer errors are larger on both (see attribution below).

## Comparison with dev (type average only)

| system | dev 200 (type average) | test (type average) |
|---|---|---|
| closed-book | 50.5% (W&B) | 48.3% |
| vector RAG | 68.5% (W&B) | 69.6% |
| `ask` v0.1 | 85.0% (this host) | 81.8% |
| `ask` v0.2 | 85.0% (W&B); 88.5% (this host, dev check) | 83.0% |
| C1 | 68.0% (this host) | 65.2% |
| oracle (answerable) | 85.3% (this host, dev check) | 87.1% |

`ask` lands about 3 points lower on test than on the dev 200 that its pipeline was selected on (Phase 3). Its lead
over vector RAG holds: +16.5 points on dev, +12.2 on test, as type averages.

## Run-to-run spread (main rows, 3 runs)

| system | overall r1 / r2 / r3 | SD (points) | per type, largest SD | questions whose label changed between runs |
|---|---|---|---|---|
| closed-book | 49.2 / 48.9 / 50.1 | 0.60 | null 3.6 | 422 |
| vector RAG | 67.9 / 68.7 / 67.5 | 0.63 | comparison 1.4 | 243 |
| `ask` v0.1 | 82.2 / 82.3 / 82.2 | 0.06 | inference 0.56 | 280 |

The host is not deterministic at temperature 0. Between 243 and 422 of 1,789 labels changed across the 3 runs. But
the accuracy barely moves: the changes mostly swap one wrong label for another, or go both ways equally. For `ask`,
some changes come through a different decomposition, which changes the retrieved context.

## Retrieval vs reasoning: the oracle run

The oracle got only the gold evidence sentences, with source, date and title headers. It answered 87.1% of the 1,578
answerable questions.

| answerable subset | ASK | ORC | ORC − ASK (95% CI) | VEC | ORC − VEC |
|---|---|---|---|---|---|
| all | 82.1% | 87.1% | +5.1 (+3.3 to +6.8) | 66.1% | +21.1 (+18.7 to +23.4) |
| comparison | 77.1% | 86.3% | +9.2 (+6.0 to +12.6) | 48.5% | +37.8 |
| inference | 93.1% | 96.3% | +3.3 (+1.5 to +5.1) | 91.9% | +4.4 |
| temporal | 73.9% | 75.5% | +1.6 (−2.5 to +5.6) | 55.7% | +19.8 |

- **The retrieval gap left for `ask` is about 5 points**, mostly on comparison. For vector RAG it is 21 points.
  Perfect evidence lifts `ask` only a little.
- **Even with perfect evidence, 12.9% of answerable questions are answered wrong, and 24.5% of temporal questions.**
  On temporal, `ask` is not significantly below the oracle. Those questions are limited by reasoning over dates, or by
  the gold labels, not by retrieval. Phase 5 found gold-label gaps in MultiHop-RAG, so some oracle "errors" may be
  label problems.
- Caveat fixed in the design: the oracle gets clean sentences with no distractors, so the gap is an upper bound on
  what better retrieval alone could add.

## Failure attribution (every wrong ASK answer, no judge)

Mean of ASK's 3 runs: 318 wrong answers out of 1,789.

| category (design section 6) | mean | share | comparison | inference | temporal | null |
|---|---|---|---|---|---|---|
| reasoning / answer error (all gold documents in context, wrong label) | 130.0 | 41% | 75 | 7 | 48 | – |
| retrieval miss, wrong label | 93.0 | 29% | 38 | 26 | 29 | – |
| retrieval miss, refused | 26.7 | 8% | 11 | 4 | 12 | – |
| wrong answer on a null question | 35.3 | 11% | – | – | – | 35 |
| wrong abstention (all gold documents in context, refused) | 29.0 | 9% | 10 | 3 | 15 | – |
| unparsed | 4.3 | 1% | 2 | 0 | 2 | – |

Per-type counts are the means over runs, rounded. Per-run counts are in `results/phase7_summary.json`.

- **Sentence level (secondary).** About 159 wrong answers per run had every gold document in context
  (wrong abstention + reasoning error). In about 50 of these, every gold evidence sentence was also in the packed
  context; in about 109, at least one evidence sentence was not. So "document present" often still means "evidence
  sentence not packed". This is the context-packing weakness that Test 3 also found.
- **The document-level miss rule is strict.** A question counts as a retrieval miss if any gold document is missing.
  About 586 of ASK's correct answers per run also had a gold document missing from the context. A missing document is
  therefore not always the cause of an error.
- **Comparison with the other systems.** Vector RAG: of 572 wrong answers per run, 417 are retrieval misses, 295 of
  them refusals. C1 (single run): 527 wrong, of which 127 are answers given to null questions and 249 retrieval misses.

## Contamination control

Closed-book gets 79.2% of inference questions right, so inference is largely answerable from the model's training
data (as on dev). A question counts as closed-book-wrong if closed-book got it wrong in at least 2 of its 3 runs.

| subset | n | ASK | VEC | ASK − VEC (95% CI) |
|---|---|---|---|---|
| closed-book wrong, all | 901 | 70.8% | 51.9% | **+19.0 (+16.0 to +22.1)** |
| — comparison | 419 | 73.9% | 43.8% | +30.1 (+25.1 to +35.1) |
| — inference | 115 | 75.1% | 74.5% | +0.6 (−5.2 to +6.7) |
| — temporal | 253 | 63.4% | 45.6% | +17.8 (+12.0 to +23.6) |
| — null | 114 | 71.9% | 72.5% | −0.6 (−6.1 to +5.6) |
| closed-book right, all | 888 | 93.7% | 84.4% | +9.3 (+7.2 to +11.6) |

By the reading rule fixed in the design: the CI on closed-book-wrong questions is above 0, so **ASK's gain over VEC is
not explained by memorised answers.** It is larger on the questions the model cannot answer from memory (+19.0 vs
+9.3), and it sits on comparison and temporal.

## Cost and latency (replaces break-even; design section 9)

| system | LLM calls / q | tokens / q (prompt + completion, mean) | $ / question (list) | $ / correct answer | extra $ per extra correct answer vs VEC | median / p90 latency |
|---|---|---|---|---|---|---|
| closed-book | 1 | 223 + 61 | $0.00007 | $0.00014 | – | 0.60 / 0.99 s |
| vector RAG | 1 | 2,129 + 56 | $0.00035 | $0.00052 | – | 0.72 / 1.06 s |
| `ask` v0.1 | 2 | 2,636 + 272 | $0.00056 | $0.00068 | **$0.0014** | 1.75 / 2.39 s |
| `ask` v0.2 | 2 | 2,637 + 274 | $0.00056 | $0.00067 | $0.0014 | (see note) |
| C1 | 2.54 | 4,481 + 159 | $0.00077 | $0.00109 | $0.0164 | 2.30 / 3.57 s |
| oracle | 1 | 425 + 55 | $0.00010 | $0.00011 | – | 0.58 / 0.83 s |

- `ask` costs $0.0002 more per question than vector RAG, about $1.45 per thousand extra correct answers.
- C1 costs more than `ask` and answers fewer questions right.
- Latency is wall time per question at 8 workers on one host, so it is indicative only.
- Note on V02: V02 ran in r1's cache directory, so it reused ASK r1's decompositions (the request is identical).
  Its latency (0.81 s median) covers one live call and is not comparable. For the same reason, V02 − ASK r1 is a pure
  effect of the answer profile.
- C1: 1.54 tool calls per question; 0.2% of questions reached the 6-call cap; 171 tool errors in 136 questions;
  7 malformed tool calls; 11 unparseable labels.

## Secondary rows

- **`ask` v0.2 vs v0.1:** v0.2 is ahead by +0.7 points overall (CI of ASK − V02: −1.9 to +0.5) and by 3.0 points on
  null (−6.6 to +0.5). The difference is not significant; v0.2 is one run. This matches the Phase 5 finding that v0.2
  is not better enough to become the default.
- **C1 vs `ask`:** `ask` is ahead by +11.7 overall, all of it on comparison (+11.5), temporal (+11.7) and null
  (+43.4); inference is equal. This confirms Phase 6 (backlog 14) on 1,789 new questions.

## Deviations and notes

- **Runner fix before the freeze:** the first dev-check attempt deadlocked in the progress print (a non-re-entrant
  lock). It was fixed (`edbf92d`) before any check result was produced and before the freeze. No model output was
  involved.
- **V02 shares ASK r1's decomposition cache** (both run in `test_r1`). This follows from the design (V02 in r1's cache
  directory). It is disclosed here because it also lowers V02's counted cost and latency.
- **Counted spend is an overcount for `ask` / V02 questions** that were only partly cached (the whole question is
  counted). This only matters for the cap; costs in the tables come from tokens at list price.
- No post-run corrections. Round 4 was not accessed. Only the provider key in the project `.env` was used (as in
  Phase 6).

## Files

- `results/phase7_test_{cb,vec,ask}_r{1,2,3}.json` and `results/phase7_test_{v02,c1,orc}_r1.json`: one row per
  question with id, type, gold, raw reply, pred, correct, gold and context documents, fact presence, tokens, calls,
  wall time, cached flag and backend model.
- `results/phase7_summary.json`: every metric, CI, McNemar test, hypothesis, attribution, contamination cut and
  predicted range above.
- `results/phase7_dev_check.json`, `results/phase7_freeze.json`, `results/phase7_projection.json`,
  `results/phase7_spend.json`.
- Code: `research/phase7.py` (runner and analysis, frozen at `0513cf8`), `tests/test_phase7.py`.
