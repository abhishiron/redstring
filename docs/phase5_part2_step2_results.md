# Phase 5 Part 2, Step 2 results: conflict detection (report-only)

> **0.5.0:** these checks were removed from the package (docs/v0.5.0_design.md E). Their code and tests are in `research/phase5_checks/`; paths and settings below are as they were. To reproduce these runs, use v0.4.1.

Date 2026-12-07. Code: commit c4ca293. Design: `docs/phase5_part2_steps23_design.md` (approved with changes,
3c3f3e6; criteria in section 3, disagreement and trap list in 2.4, fixed before running). Runs:
`results/northstar/c2_*.json`, `results/phase5/answers_c2_v0.2_words.json`,
`results/phase5/label_c2_label_v0.2_words.json`. W&B `openai/gpt-oss-120b`, temperature 0, cached. All TP/FP labels
are self-graded.

## Result: **K1 and K1b fail; `conflict_check` stays off in v0.2**

| criterion | result | verdict |
|---|---|---|
| K1 Northstar (Rounds 1–2 + probes, both profiles; 22 items, ≥ 10) | real disagreement: 11/22 = **50%**; real with correct label: 11/22 = **50%** | **fail** (< 75%) |
| K1 MultiHop (all 12 items; fewer than 30 flagged, so no sample) | real: **0/12 = 0%**; real with correct label: 0/12 | **fail** |
| K1b recall of D1–D7 | D1, D2, D4 found = **3/7** | **fail** (< 4) |
| K2 no change | answers byte-identical: v0.1 26/26 vs `v0.1_wandb`, v0.2 26/26 vs `v0.2g_wandb`, MultiHop 527/527 vs `answers_v0.2g_words`; frozen 200 cache-only: 200/200 hits, identical labels, 85.0% | pass |
| K3 cost | v0.2 Rounds 1–2: $0.000333/q on $0.000815 = **+41%**; MultiHop $0.000264/q (+32%); median latency of the call 1.2–1.6 s | pass |

Per the fixed rule (design section 3): no fix pass. `conflict_check` stays `False` in v0.2 (it never left `False`),
still available with `--set conflict_check=report`, and Step 3 runs without the conflict signal.

## Northstar items (all 22 reviewed)

- **True positives (11), all correctly labelled:** D2 new-tenant default 60 s vs proposed 30 s (`plan_vs_outcome`;
  Q2 in both profiles); D4 CSV export deferred vs scheduled for January (`plan_vs_outcome`; Q14 ×2, S01, S02 ×2,
  S08); D1 Harborline polling 60 s → 30 s (`change_over_time`; Q25 v0.1, Q19 and Q22 v0.2).
- **False positives (11):**
  - 9 × trap T4: May vs August metrics (status coverage 74% vs 82%, stale rate 18% vs 12%, coordination time 96 vs 83
    min; Q3, Q18 in both profiles). Each value is stated for its own period. The prompt says not to report these,
    and the model reported them anyway, labelled `change_over_time`.
  - 1 × trap T2 (Q20 v0.1): owner "Omar" vs "not assigned", where the second quote is a general sentence about
    ownership that does not contain the value.
  - 1 × different attributes (M7 v0.2): the customer's 25 drivers vs the 22 drivers in the pilot.
- Relation labels: every real disagreement got the right label. The problem is the pairs themselves, not the labels.

## K1b: which known disagreements were found

| id | found | note |
|---|---|---|
| D1 Harborline polling 60 → 30 s | yes | Q25 (v0.1), Q19, Q22 (v0.2) |
| D2 new-tenant default 60 vs proposed 30 | yes | Q2 both profiles |
| D3 Harborline's 30 s request vs 60 s kept | no | both documents in the context of 41 runs |
| D4 CSV export deferred vs January proposal | yes | 7 items |
| D5 customer SMS disabled vs SMS pilot proposal | no | both documents in 27 runs |
| D6 predictive ETA held back vs discovery spike | no | both documents in 28 runs |
| D7 "stale" vs "Update overdue" | no | both documents in 52 runs |

The "both documents in context" counts are document-level: the specific passages may not have survived packing or
the input filter (a passage must contain a question key item and a value). I did not check this passage by
passage. Even so, they show that the misses are mostly detector misses, not retrieval misses.

## MultiHop items (all 12 reviewed): 0 real

Different things presented as one (#1 a foul on Messi vs another player fouling out; #9 two different consent
incidents); compatible statements (#2 probable starter vs left the game; #3 cheering vs has performed there; #5, #10,
#11 progress over time); different attributes (#4); and three items whose value is not in its quote ("did not admit
wrongdoing", "not mentioned in other passage"; #6–#8). The quote check only verifies numbers inside a value, so
text values that the quote does not contain get through. #12 pairs an article that says "since Nov 11th" with a
28 Sep date.

Volume: 453 calls, 12 verified items in 10 answers. 34 items dropped by code (26 quotes not verbatim, 7 invalid
indices, 2 same document).

## What this says

- **Precision fails on the expected trap.** The model reports values stated for different periods, despite an
  explicit instruction not to, and that is most Northstar FPs. Code cannot tell "74% in May" from "74% as the
  default" without knowing the period each value belongs to: the same time-scope judgement that failed in Step 1.
- **Recall is low on status and label disagreements** (SMS, ETA, the "stale" rename, the request). It finds the
  numeric ones and the CSV plan-vs-decision pair.
- **On MultiHop there are almost no real disagreements to find** with this definition (news articles rarely state
  incompatible values for one attribute), and everything flagged is a false positive.
- A cheaper version is possible (+41% cost, 1.5 s), but not a precise one.

## Correctness fix after the verdict (not tuning; verdict unchanged)

The design (2.2) says each quote is copied verbatim from its passage **and contains its value**. The code checked
the first part (every quote must occur in its passage after normalisation). For the second it checked only values
that contain numbers; a text value ("did not admit wrongdoing", MultiHop #6) was never compared with its quote. The
validator now requires a text value to occur in its quote after the same normalisation; values with digits keep the
number check ("30 seconds" matches "30-second"). Unit test: `test_text_value_must_occur_in_its_quote`. K1 and K1b
are **not** rerun and the recorded verdict stands. The fix would have removed some of the MultiHop items (#6–#8 at
least), but it cannot touch the Northstar T4 false positives, whose values ("74%", "96 minutes") are in their quotes.

## Common cause across Steps 1 and 2

Both steps failed on the same judgement: **whether a statement or value belongs to its own period (or its own
source) rather than to the present**. The model was gpt-oss-120b both times, and the prompts stated the rule
explicitly both times.

- **Step 1 (scope tagger).** The v2 prompt says bare Yes/No, identity statements, abstentions and negative statements
  about plans are `source` (true as of the document's date), never `ongoing` or `event_outcome` on their own. The
  tagger still labelled:
  - "No." on S07 as `ongoing`;
  - "The individual is Sam Bankman‑Fried" and "The company is Google" on MultiHop as `ongoing`, compared with the
    corpus's newest date (15/15 sampled fix-pass fires false);
  - "No decisions or outcomes … are recorded in these documents" (Q8) as `event_outcome`;
  - "not yet approved / not scheduled for the January release" (Q14, S08) as an outcome dated January.
  At question level, every MultiHop question it tagged `event_outcome`/`ongoing` (285/285) was about what articles
  said, not about the present (Step 1 results, Appendix A).
- **Step 2 (conflict detector).** The prompt says not to report "values that each passage states for its own period
  or run, which the passages keep apart (for example "in May" and "in August")". 9 of the 11 Northstar false
  positives are exactly that: May vs August status coverage, stale rate and coordination time, reported as
  `change_over_time` conflicts. The other recall misses (SMS, ETA, the "stale" rename) are status and label values
  that are also time-bound.

So with this model, adding a prompt rule did not make the distinction hold, in either direction: present-tense
restatements were read as "now", and period-stated values were read as competing current values. Code can check
quotes, documents and dates. It cannot tell which period a value belongs to without that same judgement. Any later
step that needs it (CRAG, per-claim confidence) should assume this judgement is unreliable with gpt-oss-120b, and
should either get it from structure (metadata, explicit dates next to values) or test a different model family
(Step 6's judge) first.

## Spend

Northstar: 84 checked answers, ≈ $0.026 in conflict calls (answers cached). MultiHop: 453 calls ≈ $0.139. Frozen 200:
free (cache only). Total ≈ $0.17.

## Next (fixed in the design)

Step 3 (rule-based grade_evidence) is built without the conflict signal, after your go-ahead.
