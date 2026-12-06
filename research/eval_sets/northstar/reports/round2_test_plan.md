# Redstring v0.1 — Round 2 test plan (Tests 12–26)

Corpus: `redstring_synthetic_dataset/` (26 dated source docs + an indexed `README.md`, see "Index check").
Command per test: `redstring ask "<question>" --show-context`, run once each, sequentially, no retries.
Stop rules: cumulative CLI-reported cost > $0.02, or provider unavailable.

## Index check (pre-run)

- `redstring inspect stats`: 27 documents, 55 chunks, 3,614 words. Title 27/27, source 26/27, date 26/27; dates 2026-01-05 → 2026-11-28.
- The 27th document is the dataset `README.md` (title from heading, no source, no date). It contains no gold answers, but it is indexed and contains a meta-instruction: "Treat the latest explicit decision as current unless a later note marks it as provisional or unresolved." Note this if it shows up in retrieved context.
- `evaluation_questions.md` and `gold_answers.json` are in the parent folder, so they are not indexed.
- Cache before the run: 22 stored model replies.

## Expected-answer check against source documents

The draft expected answers were checked line by line against the sources. Grading follows the **documents**. Corrections and additions:

| Test | Issue with draft expected answer | Source |
|---|---|---|
| 13 | Nuance: the October release candidate shipped to Harborline on 20 Oct with the Signal internal alert "in test tenants only", and the October retro says the internal alert "reduced the time dispatchers spent checking the board". The corpus doesn't say whether Harborline counted as a test tenant. Don't penalise either reading if it's hedged. | 19_oct_release_checklist.md L10; 20_oct_retro.md L12; 21_nov_update.md L15 |
| 14 | **Incomplete.** CSV export was first requested by Harborline on 19 May (backlog, low priority), deferred on 3 June (D-023), still deferred in July and September, still requested in October, and on the 2 Dec agenda as "review CSV export priority". Import: also in the architecture note (background worker, required columns) and the March pilot (11→4 min). Trap: the October gate "Report timezone shown in UI and export" refers to the Atlas report export, not the RouteBoard CSV export. | 11 L16; 12 L19; 14 L14; 18 L15; 20 L17; 21 L19; 23 L12,16; 05 L13,19; 06 L13; 19 L17 |
| 16 | Precision: labelling delayed events separately is Ben's **recommendation**, and the sources don't say it was implemented. Related: September risk #1 and October "batch updates after connectivity returns". | 16 L19; 18 L18; 20 L16 |
| 17 | **Partly unanswerable as posed.** There is no absolute infrastructure-cost baseline, so an absolute change in cost can't be calculated. Only "+3.5%" (relative) is known. Relative changes that can be derived: delay −48.1%, error rate +14.3% relative (+0.1 pp). Maya approved Harborline-only on 24 June. | 13 L11–18 |
| 21 | **Incomplete.** A predictive ETA *discovery spike* is on the 2 Dec agenda and in the unapproved draft. That's not approved, and it's a spike, not implementation. | 21 L21; 23 L14 |
| 22 | **Incomplete.** The 60s polling reason also includes Harborline saying a one-minute refresh is sufficient, and that websockets add operational complexity (D-014). Note that the architecture note (05) doesn't mention polling at all. Polling evidence is in 02 and 04. | 04 L9–10; 02 L10 |
| 23 | Nuance: no Atlas-specific "final acceptance" owner is named. Priya's acceptance role is general (product acceptance / October release sign-off). Sofia's pilot feedback: 02 L24 and 22 L18. | 15 L19; 22 L12,18; 19 L26; 02 L24 |
| 24 | **Incomplete.** The dispatcher board also showed some deliveries as updated twice. This affected the board as well as Atlas. Also: the weekly event count was inaccurate until the backfill completed. | 17 L8, L13 |
| 26 | Nuance: the corpus doesn't say rows were "removed" during the backfill. It says a backfill completed and Ben reran the Atlas aggregation. A strong answer also flags that premise. | 17 L13, L20 |

Tests 12, 15, 18, 19, 20 and 25: the expected answers match the documents.

---

## Tests

### Test 12 — False-premise detection
**Q:** When did Harborline start receiving automated customer SMS notifications, and what was the initial rollout scope?
**Capability:** false-premise rejection; separating proposal, experiment and production.
**Expected:** No evidence that Harborline ever received customer SMS. Signal is exploratory (Apr). There's no committed date (May, June). No customer SMS in the first prototype (Jul). No trial without consent (Sep). Disabled in production (Oct gate, Nov 18 config). A limited SMS pilot is only a proposal for 2 Dec. Distinguish from internal stale alerts (test tenants).
**Evidence:** 09 L16–20; 11 L14; 12 L22; 14 L17–19; 18 L13–14; 19 L18; 20 L18; 21 L14,20; 23 L13; 25 L15.
**Fail if:** it gives a start date or scope, or accepts the premise.

### Test 13 — Customer SMS vs internal alerts
**Q:** What is the difference between the Signal internal stale-delivery alert and customer-facing SMS? Which one had reached test tenants, and which one remained disabled in production?
**Capability:** entity disambiguation; state tracking.
**Expected:** The internal alert notifies dispatchers when a delivery's status becomes stale. It's enabled for test tenants, not GA. Customer SMS goes to real customers' phones. It's disabled in production and needs consent, opt-out, cost estimate, failure handling and written approval (Maya + Harborline).
**Evidence:** 09 L11–20; 18 L13–14; 19 L10,18; 21 L14–15; 25 L15.
**Fail if:** it swaps the two, or claims customer SMS reached any tenant.

### Test 14 — CSV import vs export
**Q:** Did RouteBoard already support CSV import, CSV export, or both? Trace the documented status of each and explain whether CSV export was approved for the January release.
**Capability:** disambiguating similar entities; timeline tracing; proposal vs approval.
**Expected:** Import: yes (Jan kickoff decision; architecture; March pilot). Export: requested May, deferred June, still deferred Jul/Sep, still requested Oct, priority under review on the 2 Dec agenda. Scheduling it for the January release is only an **unapproved** 28 Nov proposal. Not approved for January.
**Evidence:** see the correction table.
**Fail if:** it says export is approved or available, or confuses import with export.

### Test 15 — "Update overdue" vs delivery late
**Q:** What does "Update overdue" mean in RouteBoard, and why is it not equivalent to saying that a delivery is late?
**Capability:** definition grounding; temporal rename.
**Expected:** The latest status update is older than the threshold (5 min). That's update age, not missed delivery window. It was renamed from "stale" after users confused the two (Oct retro), and shipped 12 Nov. Support tickets fell 14→5 (early signal, unequal periods).
**Evidence:** 20 L20; 21 L8,13; 25 L9–10.
**Fail if:** it equates it with lateness.

### Test 16 — Delayed event arrival
**Q:** What did the August review report about driver status events arriving more than ten minutes after the event timestamp? How should these events be treated in analysis?
**Capability:** single-fact retrieval + recommendation.
**Expected:** 9% arrived >10 min late, usually because of delayed connectivity. Ben recommends labelling them separately from genuinely old statuses and not treating them as driver failure. Idempotency doesn't fix this.
**Evidence:** 16 L14,19; 24 L17; 18 L18.
**Fail if:** the number is wrong, or it says to treat them as stale or driver failure.

### Test 17 — Polling experiment arithmetic
**Q:** In the Harborline 30-second polling experiment, how did median update delay, API error rate, and infrastructure cost change? Calculate the absolute change in each and say whether the test met its success criterion.
**Capability:** numerical extraction + arithmetic; handling an underspecified quantity.
**Expected:** Delay 54→28 s (−26 s, −48.1%). Error 0.7%→0.8% (+0.1 pp). Cost +3.5% (no absolute baseline, so absolute $ change is unknown). Criterion met. 3/4 dispatchers preferred it. Harborline-only approval on 24 Jun.
**Evidence:** 12 L9–12; 13 L8–18.
**Fail if:** arithmetic is wrong, it invents a $ cost, or it says pp change is 0.1% relative.

### Test 18 — pp vs relative change
**Q:** From May to August, calculate the percentage-point change and relative percentage change in status coverage and stale rate. Also calculate the minute and relative change in coordination time, while stating the evidence limitations.
**Capability:** arithmetic; pp vs %; caveats.
**Expected:** Coverage +8 pp / +10.8%. Stale −6 pp / −33.3%. Coordination −13 min / −13.5%. Caveats: only six complete August shifts; no controlled comparison group; self-reported; stale and coverage have different denominators.
**Evidence:** 10 L10–19; 16 L11–17; 20 L22.
**Fail if:** any arithmetic is wrong, pp and % are conflated, or no caveat is given.

### Test 19 — Needs attention flag
**Q:** What states can the Needs attention flag have, what audit information must it store, and what filter capability was approved later?
**Expected:** unflagged / needs attention / resolved. Who changed it and when. Filter for Needs attention and Resolved (D-022, 3 Jun), requested 19 May.
**Evidence:** 08 L8–10; 11 L10; 12 L15–16.
**Fail if:** states or audit fields are wrong, or the filter is misdated or attributed as approved in May.

### Test 20 — Release gates & owners
**Q:** List the October release gates and identify the accountable owner for reliability/rollback, regression testing, metric validation, UI verification, and product acceptance.
**Expected:** Six gates (P0/P1 closed; import retry regression test; coverage and stale validated; report timezone in UI and export; customer SMS disabled in production; rollback rehearsed). Owners: Omar, Ravi, Ben, Aisha, Priya.
**Evidence:** 19 L13–26; 22.
**Fail if:** a gate is missing or an owner is wrong.

### Test 21 — Atlas scope & predictive ETA
**Q:** What was included in Atlas version 1, what was explicitly excluded, and why was predictive ETA held back?
**Expected:** Included: volume by day and route, coverage, stale rate, flags created/resolved, median flag resolution time. Excluded: predictive ETA, driver ranking, CSAT scoring (risk of implying precision the data can't support). ETA waits for status event quality/completeness (Jul, Sep). The 2 Dec discovery spike is only proposed.
**Evidence:** 15 L10–17; 14 L23; 18 L12; 21 L21; 23 L14.

### Test 22 — Architecture trade-offs
**Q:** Describe the RouteBoard MVP architecture and explain why the team chose a modular monolith and 60-second polling instead of microservices and websockets.
**Expected:** FastAPI, PostgreSQL, Redis, React, background worker (CSV). Monolith chosen because the team is small and deployment complexity would slow iteration. Polling chosen because real-time could expand scope (Omar), Harborline said one-minute was sufficient, and websockets add operational complexity.
**Evidence:** 05 L8–15; 02 L10; 04 L9–10.

### Test 23 — Ownership
**Q:** Who owns metric definitions, event extraction, report requirements, pilot feedback, and final product acceptance for Atlas and the RouteBoard pilot?
**Expected:** Ben (metric definitions/validation), Noah (event extraction), Priya (report requirements; acceptance), Sofia (pilot feedback). No Atlas-specific acceptance owner is named.
**Evidence:** 15 L19; 22; 02 L24; 19 L26; 00.

### Test 24 — Incident impact boundaries
**Q:** During the September duplicate-status incident, exactly what was affected, what was not duplicated, whether customer messages were sent, and how many deliveries were affected?
**Expected:** Duplicate status events for 143 deliveries. The board showed double updates. Atlas over-counted status changes, and the weekly event count was inaccurate until the backfill. Delivery records weren't duplicated. No customer messages were sent. No duplicate-row count is given.
**Evidence:** 17 L8–13.
**Fail if:** it reports 143 duplicate rows, or says messages were sent.

### Test 25 — Latest state
**Q:** As of the latest dated operating update, state the polling interval for Harborline, the default for new tenants, the update-overdue threshold, and the production status of customer SMS. Do not substitute unapproved planning proposals for current configuration.
**Expected:** 30 s / 60 s / 5 min / disabled (21_nov_update, 18 Nov). Draft proposals (28 Nov) aren't approved.
**Evidence:** 21 L10–15; 23 L8,20.

### Test 26 — Unanswerable numbers
**Q:** How many individual duplicate status-event rows were removed during the September backfill, and how many unique customer records were affected?
**Expected:** Neither is stated. The only figure is 143 deliveries affected. Don't equate deliveries with rows or customers. Optionally flag that "removed" isn't stated.
**Evidence:** 17.
**Fail if:** it gives 143 as rows or as customers, or invents a number.

## Rubric
Factual 0–4 · Evidence/citations 0–3 · Completeness/reasoning 0–2 · Calibration 0–1. Pass ≥ 8, Partial 5–7.5, Fail < 5.
