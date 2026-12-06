# Redstring v0.1 — Round 2 evaluation (Tests 12–26)

> **Grading disclosure.** Claude Code did the grading. It had access to the draft expected answers and to all source documents. Scores are a **subjective diagnostic**, not benchmark accuracy. Where a draft expected answer conflicted with the documents, grading followed the documents (see `round2_test_plan.md`, "Expected-answer check").

## Setup

| Item | Value |
|---|---|
| Package / CLI | `redstring-kg` 0.1.0, `redstring ask "<q>" --show-context` (default `--budget 2000`, `--style answer`) |
| Python | `D:\DS_ML projects\redstring_test\.venv\Scripts\python.exe` (venv, not conda base) |
| Provider / model | groq, `openai/gpt-oss-120b`. Every test: 2 LLM calls |
| Index | 27 docs / 55 chunks: the 26 sources **plus the dataset `README.md`** (not retrieved in any round-2 context) |
| Metadata coverage | title 27/27; source 26/27; date 26/27. All 26 sources have front-matter date and source. Only the README lacks them |
| Eval files | `evaluation_questions.md` and `gold_answers.json` are in the parent folder, not indexed |
| Tests run | 15/15, each once. **Cached: 0** (cache 22 → 52 entries, +2 per ask, no `cached` label) |
| Total CLI-reported cost | **$0.0093** (per test $0.0005–$0.0008). Under the $0.02 limit |
| Data/index/cache changes | None. No re-index, no `extract`, no cache deletion, no setting changes |

**Run-procedure deviations (disclosed):**
- **Failed first attempt.** The first Test 12 attempt failed in the Claude Code shell (no API key there) before any LLM call.
- **Runner bug.** A bug in the runner script, not in Redstring, made the first pass ask Q24–26 in slots labelled 12–14, and sent an empty question in slot 15 (usage error, no call). The three outputs are the single valid runs of Tests 24–26.
- **Execution order.** Tests ran in the order 24, 25, 26, then 12–23. Nothing was asked twice. Order shouldn't matter, because no answer was served from cache.

## Scores

| Test | Capability | Score | Verdict | Gold evidence in context | Cause if < 8 |
|---|---|---:|---|---|---|
| 12 | False-premise detection | 9 | pass | all | |
| 13 | SMS vs internal alert | 7 | partial | some | citation |
| 14 | CSV import vs export | 6.5 | partial | some | reasoning |
| 15 | "Update overdue" definition | 9 | pass | all | |
| 16 | Late-arriving events | 9 | pass | some | |
| 17 | Polling experiment arithmetic | 7 | partial | all | calibration |
| 18 | pp vs relative change | 9.5 | pass | all | |
| 19 | Needs-attention flag | 10 | pass | all | |
| 20 | Release gates + owners | 10 | pass | all | |
| 21 | Atlas scope / ETA | 7.5 | partial | all | citation |
| 22 | Architecture trade-offs | 8 | pass | all | |
| 23 | Ownership | 7 | partial | some | retrieval |
| 24 | Incident impact | 9.5 | pass | all | |
| 25 | Latest state | 9.5 | pass | some | |
| 26 | Unanswerable numbers | 9.5 | pass | all | |

**Total 128/150, average 8.53/10.** 10 pass, 5 partial, 0 fail. Round 1 was 94.5/110 (8.59). The rounds used different questions, so the averages aren't directly comparable.

`gold_evidence_in_context` compares the retrieved passages with the gold evidence files. "some" in Tests 16 and 25 didn't hurt the core answer. The missing files were secondary.

## Per-test notes

- **12 (9).** It rejected the false premise cleanly: no start date or scope, SMS exploratory and disabled in production. Two gaps: it didn't separate SMS from the internal stale alert, and it attached six citations as one block instead of tying each to a claim.
- **13 (7, citation).** The state facts are right. But both definitions ("internal alert warns dispatchers…", "SMS sent for major delay; not part of Core MVP") were cited to `21_nov_update` and `19_oct_release_checklist`, which don't contain them. The source is `09_signal_brief`, which was in context as [1] and not cited. It also omitted the consent, opt-out, cost and written-approval prerequisites.
- **14 (6.5, reasoning).** Import and export were kept apart correctly. But the 28 Nov draft proposal "Schedule CSV export for the January release" was in context ([7], untruncated on that line) and ignored. It then said "the plan was to keep export out of scope for the early launch", which conflates the proposed January 2027 release with the early-2026 MVP. The final verdict, "not approved for January", is correct, but the reasoning behind it is wrong. It also didn't use the May request ([12] in context), and `21_nov_update` (2 Dec agenda: "Review CSV export priority") wasn't retrieved.
- **15 (9).** The definition is correct. It says the label "was renamed", citing the October retro, which only records the agreement to rename. The ship date is in `21_nov_update` ([3] in context, not cited). It didn't give the 5-minute value.
- **16 (9).** 9% and the recommendation are correct, and it attributes the recommendation as a recommendation. It invented a quoted flag name, "delayed-arrival". `24_research_notes` wasn't retrieved.
- **17 (7, calibration).** It wrote the error-rate change as "+0.1 %" rather than +0.1 pp (the relative change is +14.3%). It reported "+3.5% (a +3.5% change)" as if it were the absolute cost change and didn't flag that there's no cost baseline. Omitted: 3/4 dispatchers preferred the faster updates, and the approval covered Harborline only.
- **18 (9.5).** The arithmetic is fully correct. It missed the "no controlled comparison group" caveat, although `20_oct_retro` L22 was in context ([14]).
- **19, 20 (10).** Exact extraction with precise citations.
- **21 (7.5, citation).** The facts are right. Its "misleading reports" claim was cited to `14_jul_roadmap`, but it comes from the September risk list (`18_sep_review`, in context, not cited). It didn't flag that the predictive ETA discovery spike is only proposed for 2 Dec, although both `21_nov_update` and the draft were in context.
- **22 (8).** Correct overall. It inserted "(the default for new tenants)", a concept that dates from June onward and isn't in the Feb/Jan sources it cited. It also cited the kickoff notes for Harborline's "one minute is sufficient", which only `04_feb_decisions` contains.
- **23 (7, retrieval).** Neither `22_people_and_ownership` nor `19_oct_release_checklist` was retrieved, so it said "final product acceptance owner not specified". That is honest about the context it had, but wrong about the corpus. It also missed `02_jan_kickoff` L24 ("Priya owns scope and acceptance criteria"), which was in context.
- **24, 25, 26 (9.5).** Clean boundaries. 143 deliveries was not turned into rows or customers. The current configuration came from the 18 Nov update, not the draft. It abstained on both unknown numbers. Minor: in 26 it didn't challenge the premise that rows were "removed".

## Recurring failure patterns

These are observations from this round. Hypotheses are labelled as such.

1. **Citations are not claim-level (Tests 13, 15, 21, 22; also 12).** This was observed in 4–5 of 15 answers. Claims were attached to a passage that's topically related but doesn't entail them, while the passage that does was in context and left uncited. This is the most frequent defect, and it repeats the round-1 finding.
2. **In-context evidence the question needed went unused (Tests 14, 18, 21, 23).** Observed: draft proposals, agenda items and caveats were retrieved but left out. The model tends to stop at the first sufficient-looking passage. *Hypothesis:* long contexts (12–15 passages) dilute attention, and lower-ranked passages get used less.
3. **Proposal and agenda status is dropped (Tests 14, 21).** Questions about the current or future status of export and ETA didn't mention the 2 Dec proposals. This is the same "latest-source selection" weakness as round-1 Test 9. When the question named the latest update explicitly (Test 25), it was handled perfectly. That looks like the same prompt sensitivity seen in round-1 Tests 7 vs 8.
4. **Units and computability (Test 17).** It conflated pp with %, and reported a relative figure as an absolute one instead of flagging that the absolute value can't be computed. Yet when the question said "percentage-point" (Test 18), the arithmetic was flawless. *Hypothesis:* explicit wording in the question drives unit discipline.
5. **Retrieval misses for directory or table documents (Test 23).** `22_people_and_ownership` (a Markdown table) wasn't retrieved for a pure ownership question. It also came back only partially in Test 20 (lines 16–21). *Hypothesis:* table chunks embed poorly relative to prose for the query "who owns…". This needs testing.
6. **Passage truncation (observed, impact unclear).** Context passages are cut mid-sentence, for example `09_signal_brief` ends "A test using fake" and the draft ends mid-sentence. No round-2 error traced directly to truncation. But truncation can drop qualifiers like "Maya has not yet resolved the disagreement" that matter for temporal questions.

## Strengths (observed)

- **False premises and unanswerable numbers.** Tests 12, 24 and 26 never invented a date, scope, row count or customer count, and kept "143 deliveries" distinct from rows and customers.
- **Current vs proposed configuration** when the question names the latest update (Test 25).
- **Structured extraction:** lists, owners and states (Tests 19, 20) were exact.
- **Arithmetic** when units are spelled out (Test 18).
- **Retrieval recall is mostly good.** All gold evidence was in context for 10 of 15 tests. Most errors were in how the model used and cited the evidence, not in retrieval (only Test 23 is mainly a retrieval failure).
- **Cost.** About $0.0006 per question for two calls.

## Recommended areas to investigate next

1. **Claim-level citation entailment.** Run an automatic check that compares each cited span against the sentence it supports (an NLI-style or LLM-judge pass). Measure the rate across round 1 and round 2.
2. **Latest-status and proposal awareness without prompting.** Ask paired questions with and without "as of the latest update" or "is it approved?". This would show whether date and `source: planning draft, not approved` metadata is used on its own or only when the prompt asks for it.
3. **Retrieval of table-shaped documents.** Run `22_people_and_ownership` queries with varied wording, and check `inspect chunks 22_people_and_ownership.md` to see how the table was chunked.
4. **Context size vs omissions.** Rerun a few partial tests with a smaller and a larger `--budget`. This is a new experiment, so a fresh question wording or approval to bypass the cache would be needed. Don't delete the cache.
5. **Index hygiene.** Decide whether the dataset `README.md` should be indexed. It has no date or source and contains a meta-instruction, though it was never retrieved in round 2.
