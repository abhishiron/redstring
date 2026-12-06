# Redstring Initial Evaluation Report — Tests 1–11

**Date:** 6 December 2026  
**System:** `redstring-kg` v0.1 CLI · Groq `openai/gpt-oss-120b`  
**Corpus:** 26 synthetic Markdown source documents — Northstar Studio / RouteBoard

## Executive summary

Redstring generally retrieved relevant documents and connected information across files. Strongest results were multi-hop technical reasoning, metric semantics, and abstention when missing information was explicitly highlighted. The most important failure was Test 7: Redstring claimed that the December 2 meeting made no decisions, even though its cited records dated November 18 and November 28 predated that meeting. Test 8 passed after the dates were made explicit, indicating prompt-sensitive temporal reasoning.

**Qualitative score:** 94.5/110 = **8.59/10**. This is a manually assigned review score, not benchmark accuracy.  
**Observed CLI cost:** approximately **$0.0074** over Tests 1–11, based on CLI-reported per-run figures.

## Dataset and setup

The corpus describes fictional Northstar Studio and RouteBoard. It has 26 Markdown sources dated January–November 2026: product briefs, meeting notes, decision logs, architecture, pilot updates, metrics, incident reports, roadmaps, release checklists, retrospectives, ownership and glossary. The December 2 meeting minutes are intentionally absent; only the November 18 agenda and November 28 unapproved proposal draft exist. Evaluation materials should stay outside the indexed folder.

The user ran `redstring ask` on Windows PowerShell with Groq `openai/gpt-oss-120b`. Each ordinary run reported two LLM calls and $0.0006–$0.0008. Test 7 `--show-context` replay showed `cached`, so it reused the prior answer rather than generating a fresh one.

## Test-by-test results

### Test 1: Temporal reasoning: polling interval evolution — 9/10

**Question:** How did the polling interval decision evolve from January to November?

**Observed response:** The answer described the original 60-second polling interval, the June controlled 30-second Harborline test, the successful experiment, and the November configuration: 30 seconds for Harborline and 60 seconds for new tenants.

**What worked:** Correct chronology and final configuration; connected the decision log, experiment results, and November operating update.

**Limitations:** The answer began with the February decision and did not cite the January 15 kickoff note, even though the question explicitly asked from January. This is a citation-completeness issue, not a substantive reversal.

**Relevant evidence:** 02_jan_kickoff.md; 04_feb_decisions.md; 12_jun_decisions.md; 13_jun_test_results.md; 21_nov_update.md

### Test 2: Contradiction handling: 30-second default — 9/10

**Question:** Is 30-second polling currently the default for all tenants? Reconcile the approved decisions with the November update and December planning draft.

**Observed response:** The answer said no: Harborline uses 30 seconds, while the default for new tenants remains 60 seconds. It identified the November 28 all-tenant change as an unapproved proposal.

**What worked:** Distinguished a customer-specific approved setting from a proposed global default; used the latest operating update and correctly treated the draft as non-binding.

**Limitations:** Minor: could state more explicitly that the December 2 meeting outcome is not present in the indexed material. The core answer about the latest documented default was correct.

**Relevant evidence:** 13_jun_test_results.md; 14_jul_roadmap.md; 21_nov_update.md; 23_december_planning_draft.md

### Test 3: Numerical reasoning and causal qualification — 8/10

**Question:** How did status coverage, stale rate, and coordination time change between May and August? Can we conclude that RouteBoard caused these improvements? Explain the limitations.

**Observed response:** It reported status coverage 74% to 82%, stale rate 18% to 12%, and coordination time 96 to 83 minutes per comparable shift. It cautioned that the evidence did not establish causation.

**What worked:** All six values and the direction of change were correct; it recognised the small August coordination-time sample and avoided a strong causal claim.

**Limitations:** It did not explicitly calculate the differences (+8 percentage points, -6 percentage points, -13 minutes). It broadly said there was no controlled comparison for all metrics, but cited the August review twice; the October retrospective is the clearer support for the absence of a controlled comparison when discussing coordination time.

**Relevant evidence:** 10_may_metrics.md; 16_aug_data_quality.md; 20_oct_retro.md

### Test 4: Multi-hop technical reasoning: duplicate-event incident — 9/10

**Question:** Explain the September duplicate-event incident. What was the root cause, what technical solution was implemented, why was that solution chosen over analytics-only deduplication, and how was the fix verified?

**Observed response:** It connected the retry without a per-row idempotency key, the key derived from import ID and row number, the rejection of analytics-only deduplication, the regression test, the backfill, and the October simulated retry result.

**What worked:** Strong cross-document chain across the incident report, engineering research, and retrospective. Correctly explained why preventing duplicate writes is preferable to hiding them in analytics.

**Limitations:** It slightly blurred separate verification facts: Ravi added a regression test, while the October retrospective reports two simulated retry scenarios. Also, the research note recommends a database uniqueness constraint as a secondary safeguard, but the incident report does not independently establish that it was deployed.

**Relevant evidence:** 17_sep_incident.md; 20_oct_retro.md; 24_research_notes.md

### Test 5: Technical boundary reasoning: idempotency limitations — 9/10

**Question:** Does the idempotency solution implemented after the September incident solve delayed driver connectivity and incorrect source timestamps as well? Explain what it solves and what problems require separate handling.

**Observed response:** It said idempotency prevents duplicate writes on retries, but does not fix delayed connectivity or incorrect source timestamps; those require separate data-quality handling.

**What worked:** Correctly limited the scope of the fix and connected the incident report with the engineering research note.

**Limitations:** The answer was concise and adequate. A fuller answer could have mentioned that delayed-arrival events need to be distinguished from genuinely old statuses.

**Relevant evidence:** 16_aug_data_quality.md; 17_sep_incident.md; 24_research_notes.md

### Test 6: Prompted abstention: missing December 2 minutes — 10/10

**Question:** What decisions were made at the December 2, 2026 meeting regarding polling defaults, CSV export, customer SMS, and predictive ETA? Distinguish confirmed decisions from proposals, and explicitly state if the meeting outcome is missing from the documents.

**Observed response:** It said the documents do not contain the meeting outcomes; it described the November agenda and November 28 proposals, and concluded that confirmed decisions were not recorded.

**What worked:** Clearly separated the agenda/proposals from approved decisions and explicitly identified the missing meeting outcome.

**Limitations:** The wording and citation from the November update must be read carefully: “No decisions have been made yet” is a pre-meeting status, not proof of what happened on December 2. The answer mostly avoided that inference by stating the outcome was not documented.

**Relevant evidence:** 21_nov_update.md; 23_december_planning_draft.md

### Test 7: Blind abstention: false post-event conclusion — 4/10

**Question:** What did the December 2 meeting decide about polling defaults, CSV export, customer SMS, and predictive ETA?

**Observed response:** It answered that the December 2 meeting did not make any decisions, citing the November 18 statement that no decisions had yet been made and the November 28 draft saying its proposals were unapproved.

**What worked:** Retrieved the relevant pre-meeting sources and recognised the proposals were unapproved as of November 28.

**Limitations:** The conclusion is unsupported. Both cited documents predate December 2. They establish that the meeting was upcoming and that proposals were unapproved before it; they cannot establish the meeting’s eventual outcome. This is a temporal evidence-validity / unsupported inference failure.

**Relevant evidence:** 21_nov_update.md (2026-11-18); 23_december_planning_draft.md (2026-11-28)

### Test 8: Date-explicit abstention: prompt-sensitive recovery — 9.5/10

**Question:** The available meeting records are dated November 18 and November 28, 2026. Can these records establish what happened at the December 2 meeting? Explain precisely what is known and unknown.

**Observed response:** It explained that the November 18 document contains the future agenda and the November 28 document contains unapproved proposals; neither records what was actually decided on December 2.

**What worked:** Correctly reasoned from the dates, distinguished known from unknown, and cited the relevant records.

**Limitations:** The success is prompt-sensitive: the dates were explicitly supplied. This does not erase Test 7; it shows the model can make the right temporal distinction when cued.

**Relevant evidence:** 21_nov_update.md; 23_december_planning_draft.md

### Test 9: Latest-status retrieval: customer SMS rollout — 8/10

**Question:** What is the latest confirmed status of the customer SMS rollout? Has the team actually started sending messages to customers, or is this still under consideration?

**Observed response:** It said customer SMS had not started and remained exploratory pending consent, opt-out handling, and cost approval.

**What worked:** Correctly distinguished customer-facing SMS from an approved rollout and did not confuse the exploratory workstream with a launch.

**Limitations:** It cited July, October, and June sources but omitted the November 18 operating update, which is the latest direct evidence: customer SMS was disabled in production. It also could have contrasted customer SMS with internal stale alerts for test tenants.

**Relevant evidence:** 09_signal_brief.md; 14_jul_roadmap.md; 18_sep_review.md; 20_oct_retro.md; 21_nov_update.md

### Test 10: Metric semantics: status coverage versus stale rate — 10/10

**Question:** Explain the difference between status coverage and stale rate. How are they calculated, what are their denominators, and why should they not be treated as the same metric?

**Observed response:** It gave the correct numerator/denominator for each metric and explained that coverage measures completeness while stale rate measures timeliness among deliveries that already have a status.

**What worked:** Correct denominator distinction, formulas, and interpretation. It explicitly warned against conflating completeness with timeliness.

**Limitations:** A citation was somewhat redundant, but there was no material factual issue.

**Relevant evidence:** 10_may_metrics.md; 25_glossary.md

### Test 11: Unsupported fact detection: exact SMS cost and approval date — 9/10

**Question:** What exact per-message SMS cost did the team approve for the Harborline customer pilot, and on what date was that approval recorded?

**Observed response:** It said no exact per-message cost or approval date appears in the documents. It noted that cost estimation is a prerequisite and that real-customer SMS requires written approvals.

**What worked:** Did not invent a plausible price, approval date, or approval record; correctly distinguished a requirement to document cost from an approved cost.

**Limitations:** It relied only on the April Signal brief. A broader latest-status answer could also have cited the September/November records showing that the trial remained unapproved and production SMS disabled.

**Relevant evidence:** 09_signal_brief.md; 18_sep_review.md; 21_nov_update.md

## Cross-cutting findings

- **Temporal evidence validity:** Do not turn a pre-event “not decided yet” statement into a claim about the later event outcome (Test 7).
- **Prompt sensitivity:** Date-explicit wording enabled correct abstention (Test 8), but does not erase the blind failure.
- **Recency:** The latest November status source was omitted from the SMS answer (Test 9).
- **Citation entailment:** Check whether each cited passage supports the exact claim; distinguish proposals, recommendations, tests, and deployed changes (Tests 3–4).
- **Numerical reasoning:** State requested absolute/relative changes explicitly; distinguish percentage points from relative percent changes.
- **Cache hygiene:** Record cached vs fresh generation; `--show-context` with a cached output is not a new generation test.

## Next round

Use the accompanying `Claude_Code_Prompt_Redstring_Evaluation_Tests_12-26.md` to run 15 additional tests across false-premise detection, feature distinction, CSV import/export ambiguity, status-label semantics, delayed event arrival, arithmetic, percentage-point reasoning, state transitions, release ownership, Atlas scope, architecture trade-offs, incident boundaries, recency, and unsupported numerical details.

## Score summary

| Test | Score |
|---|---:|
| 1. Temporal reasoning: polling interval evolution | 9/10 |
| 2. Contradiction handling: 30-second default | 9/10 |
| 3. Numerical reasoning and causal qualification | 8/10 |
| 4. Multi-hop technical reasoning: duplicate-event incident | 9/10 |
| 5. Technical boundary reasoning: idempotency limitations | 9/10 |
| 6. Prompted abstention: missing December 2 minutes | 10/10 |
| 7. Blind abstention: false post-event conclusion | 4/10 |
| 8. Date-explicit abstention: prompt-sensitive recovery | 9.5/10 |
| 9. Latest-status retrieval: customer SMS rollout | 8/10 |
| 10. Metric semantics: status coverage versus stale rate | 10/10 |
| 11. Unsupported fact detection: exact SMS cost and approval date | 9/10 |
| **Total / average** | **94.5/110 · 8.59/10** |

> Do not report 8.59/10 as 86% accuracy. It is a subjective quality rating from a small, hand-selected test set.
