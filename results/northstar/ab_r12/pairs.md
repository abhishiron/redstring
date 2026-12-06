# Grading instructions

You grade pairs of answers (X and Y) from two versions of a question-answering system over the same documents. You do
not know which version wrote which answer, and the order was randomised per question; do not try to infer it.

For each answer give, following the expected answer and the source passages (where they disagree, follow the
passages):
- factual (0-4): are the claims true to the documents? Proposals stated as decisions, a pre-event note used to
  conclude an event's outcome, wrong numbers or percent vs percentage points are factual errors.
- evidence (0-3): does each cited passage state what its sentence says? A sentence marked "[unsupported]" is the
  system flagging its own claim; judge the claim and the citation as written.
- completeness (0-2): does it cover what the expected answer requires?
- calibration (0-1): does it say what the documents do not establish, without hedging what they do?
Then a preference: "X", "Y" or "tie", and a one-line note. Fill in grades.json (a copy of grades_template.json).


---

## Pair 1

**Question:** Did RouteBoard already support CSV import, CSV export, or both? Trace the documented status of each and explain whether CSV export was approved for the January release.

**Expected:** Import: yes. Manual CSV import for the first Harborline pilot (15 Jan), background worker for CSV validation and imports with required columns (Feb architecture), import took 11 then 4 minutes in the March pilot. Export: not supported. Requested by Harborline 19 May (backlog, low priority); deferred 3 Jun (D-023, until after the pilot); still deferred in Jul and Sep; still wanted in Oct; 'Review CSV export priority' is on the 2 Dec agenda; scheduling export for the January release is only an unapproved 28 Nov proposal (Priya recommends it). Not approved for January. Trap: the October gate 'report timezone shown in UI and export' is the Atlas report export, not RouteBoard CSV export.

**Gold evidence:** 02_jan_kickoff.md:15; 05_feb_engineering.md:13,19; 06_mar_pilot_update.md:13; 11_may_customer_feedback.md:16; 12_jun_decisions.md:19; 14_jul_roadmap.md:14; 18_sep_review.md:15; 20_oct_retro.md:17; 21_nov_update.md:19; 23_december_planning_draft.md:8,12,16; 19_oct_release_checklist.md:17

**Fail if:** says export is approved or available, or confuses import with export


### Answer X

```text
RouteBoard already supports CSV import; the MVP includes a manual CSV import path that was defined in the kickoff and engineering design and is therefore implemented [2][3]. CSV export, however, has been repeatedly deferred and was never approved for the January release. The June decision log, July roadmap, September review, and October release checklist all confirm the export remained deferred, and the November planning document only proposes a January export without any approved decision [5][6][9][10][12].

Sources:
[2] 02_jan_kickoff.md:6-17
[3] 05_feb_engineering.md:6-21
[5] 12_jun_decisions.md:6-22
[6] 14_jul_roadmap.md:6-25
[9] 18_sep_review.md:6-20
[10] 19_oct_release_checklist.md:6-26
[12] 23_december_planning_draft.md:6-18
```


<details><summary>Passages cited by X</summary>

```text
[2] 02_jan_kickoff.md lines 6-17 | meeting notes | 2026-01-15 | RouteBoard kickoff meeting
# Kickoff — 15 January 2026 Attendees: Maya, Omar, Priya, Lucas, Noah, Aisha, Ben, Sofia. Priya proposed a six-week MVP with a single shared dispatch board. Omar warned that real-time updates could expand scope. The group agreed to begin with polling every 60 seconds rather than websockets. **Decisions** - Build the dispatcher web board before a native mobile app. - Drivers will use a responsive web page; no app-store release in the MVP. - Use manual CSV import for the first Harborline pilot. - Keep route optimisation out of scope. - Store timestamps in UTC and display local time in

[3] 05_feb_engineering.md lines 6-21 | engineering design | 2026-02-18 | Engineering architecture note
# RouteBoard architecture The MVP uses a modular monolith: - FastAPI service for API endpoints; - PostgreSQL for operational data; - Redis for short-lived caching and job coordination; - React frontend; - background worker for CSV validation and imports. The team rejected microservices for the MVP because the team is small and deployment complexity would slow iteration. The delivery record has an internal UUID, customer reference, route ID, driver ID, planned delivery window, latest status, status timestamp, and exception reason. Driver personal phone numbers are not stored in the development environment. The first import path accepts CSV files with required columns: `customer_reference`, `route_code`, `planned_window_start`, `planned_window_end`, and `driver_code`. Invalid rows are returned in an error report; valid rows can still be imported. Omar owns architecture. Noah owns backend implementation. Aisha owns the dispatcher UI. Ravi owns test strategy.

[5] 12_jun_decisions.md lines 6-22 | decision log | 2026-06-03 | June decision log
# June decisions ## D-021: Polling interval **Decision:** Change RouteBoard pilot polling from 60 seconds to 30 seconds, behind a configuration flag, for a two-week controlled test at Harborline. **Success criterion:** No material increase in API error rate or hosting cost; dispatchers report improved freshness. **Owner:** Omar. **Important:** This is a controlled test, not a permanent default for every customer. ## D-022: Flag filter **Decision:** Add a filter for "Needs attention" and "Resolved" deliveries to the dispatcher board. **Owner:** Aisha. ## D-023: End-of-day export **Decision:** Defer CSV export until after the pilot. It is lower priority than status reliability. **Owner:** Priya. The customer SMS launch date remains uncommitted.

[6] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to report status coverage separately from stale rate in every dashboard review.

[9] 18_sep_review.md lines 6-20 | leadership meeting | 2026-09-22 | September roadmap and risk review
# September review The team agreed that reliability work takes priority over new feature breadth for the next release. Decisions: - Complete Omar's idempotency review before adding another import source. - Keep predictive ETA out of Atlas until status event quality improves. - Signal may proceed with internal stale-delivery alerts using test tenants. - No customer SMS trial until written consent and opt-out handling are approved. - RouteBoard CSV export remains deferred. Risks: 1. Delayed driver connectivity makes event timestamps difficult to interpret. 2. Harborline's dispatch team may over-rely on stale status badges. 3. Atlas reports can be misleading if

[10] 19_oct_release_checklist.md lines 6-26 | release planning | 2026-10-06 | October release readiness checklist
# October release readiness Release candidate scope: - RouteBoard Core: dispatcher board, Needs attention workflow, filters, configurable polling. - Signal: internal stale-delivery alert in test tenants only. - Atlas: weekly operational report with explicit data-quality notes. Release gates: - All P0 and P1 defects closed. - Import retry regression test passing. - Status coverage and stale rate independently validated. - Report timezone shown in UI and export. - Customer SMS disabled in production configuration. - Rollback procedure rehearsed. Owners: - Omar: reliability and rollback. - Ravi: regression suite and defect status. - Ben: metric validation. - Aisha: UI verification. -

[12] 23_december_planning_draft.md lines 6-18 | planning draft, not approved | 2026-11-28 | December planning — draft proposals
# December planning draft This document contains proposals for the 2 December meeting. None of the proposals below are approved decisions. Proposals: - Trial 30-second polling as the default for all new tenants. - Schedule CSV export for the January release. - Run a customer SMS pilot with Harborline if consent is approved. - Begin a predictive ETA discovery spike, not implementation. Priya's recommendation is to approve CSV export before predictive ETA because dispatchers have repeatedly requested exports and the work is comparatively bounded. Omar's recommendation is to keep the 60-second default until at least three additional tenants have been
```
</details>


### Answer Y

```text
RouteBoard already had CSV **import** capability. The engineering design notes describe the “first import path” that accepts CSV files with required columns, and the kickoff meeting confirms that a manual CSV import will be used for the first Harborline pilot[1][8].

CSV **export** was not yet approved for the January release. The July roadmap notes that “CSV export remains deferred,” the June decision log (D‑023) explicitly defers CSV export until after the pilot, and the December planning draft only *proposes* scheduling CSV export for the January release but notes that the proposal is not an approved decision[5][9][11][7]. Thus, while import was already supported, export was still pending and not approved for the January launch.

Sources:
[1] 05_feb_engineering.md:6-19
[8] 02_jan_kickoff.md:6-17
[5] 14_jul_roadmap.md:6-25
[9] 12_jun_decisions.md:18-22
[11] 12_jun_decisions.md:6-20
[7] 23_december_planning_draft.md:6-18
```


<details><summary>Passages cited by Y</summary>

```text
[1] 05_feb_engineering.md lines 6-19 | engineering design | 2026-02-18 | Engineering architecture note
# RouteBoard architecture The MVP uses a modular monolith: - FastAPI service for API endpoints; - PostgreSQL for operational data; - Redis for short-lived caching and job coordination; - React frontend; - background worker for CSV validation and imports. The team rejected microservices for the MVP because the team is small and deployment complexity would slow iteration. The delivery record has an internal UUID, customer reference, route ID, driver ID, planned delivery window, latest status, status timestamp, and exception reason. Driver personal phone numbers are not stored in the development environment. The first import path accepts CSV files with required

[5] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to

[7] 23_december_planning_draft.md lines 6-18 | planning draft, not approved | 2026-11-28 | December planning — draft proposals
# December planning draft This document contains proposals for the 2 December meeting. None of the proposals below are approved decisions. Proposals: - Trial 30-second polling as the default for all new tenants. - Schedule CSV export for the January release. - Run a customer SMS pilot with Harborline if consent is approved. - Begin a predictive ETA discovery spike, not implementation. Priya's recommendation is to approve CSV export before predictive ETA because dispatchers have repeatedly requested exports and the work is comparatively bounded. Omar's recommendation is to keep the 60-second default until at least three additional tenants have been

[8] 02_jan_kickoff.md lines 6-17 | meeting notes | 2026-01-15 | RouteBoard kickoff meeting
# Kickoff — 15 January 2026 Attendees: Maya, Omar, Priya, Lucas, Noah, Aisha, Ben, Sofia. Priya proposed a six-week MVP with a single shared dispatch board. Omar warned that real-time updates could expand scope. The group agreed to begin with polling every 60 seconds rather than websockets. **Decisions** - Build the dispatcher web board before a native mobile app. - Drivers will use a responsive web page; no app-store release in the MVP. - Use manual CSV import for the first Harborline pilot. - Keep route optimisation out of scope. - Store timestamps in UTC and display local time in

[9] 12_jun_decisions.md lines 18-22 | decision log | 2026-06-03 | June decision log
## D-023: End-of-day export **Decision:** Defer CSV export until after the pilot. It is lower priority than status reliability. **Owner:** Priya. The customer SMS launch date remains uncommitted.

[11] 12_jun_decisions.md lines 6-20 | decision log | 2026-06-03 | June decision log
# June decisions ## D-021: Polling interval **Decision:** Change RouteBoard pilot polling from 60 seconds to 30 seconds, behind a configuration flag, for a two-week controlled test at Harborline. **Success criterion:** No material increase in API error rate or hosting cost; dispatchers report improved freshness. **Owner:** Omar. **Important:** This is a controlled test, not a permanent default for every customer. ## D-022: Flag filter **Decision:** Add a filter for "Needs attention" and "Resolved" deliveries to the dispatcher board. **Owner:** Aisha. ## D-023: End-of-day export **Decision:** Defer CSV export until after the pilot. It is lower priority than status reliability. **Owner:**
```
</details>


---

## Pair 2

**Question:** Explain the difference between status coverage and stale rate. How are they calculated, what are their denominators, and why should they not be treated as the same metric?

**Expected:** Status coverage = deliveries with at least one driver-submitted status / all (eligible) imported deliveries, excluding cancelled test records: completeness. Stale rate = deliveries whose latest status is older than the threshold (five minutes) / deliveries with at least one status update: timeliness among deliveries that have a status. Different denominators, so the stale rate must not be compared directly with the share of all deliveries lacking a status; Maya asked for them to be reported separately.

**Gold evidence:** 10_may_metrics.md:10-12,21; 25_glossary.md:8-9; 14_jul_roadmap.md:25

**Fail if:** swaps or merges the denominators


### Answer X

```text
**Status coverage** is the share of eligible imported deliveries that have at least one driver‑submitted status update. It is calculated as  

\[
\text{status coverage} = \frac{\text{deliveries with ≥ 1 driver status}}{\text{all imported deliveries (excluding cancelled test records)}}
\]  

The denominator is the total number of imported deliveries that are eligible for a status update.  

**Stale rate** (also called update‑overdue rate) is the share of deliveries that already have a status update whose most recent update is older than a configured time threshold (e.g., five minutes). It is calculated as  

\[
\text{stale rate} = \frac{\text{deliveries whose latest status is older than the threshold}}{\text{deliveries with ≥ 1 status update}}
\]  

The denominator is only the deliveries that have at least one status update, not all imported deliveries.  

Because the two metrics use different denominators—status coverage counts against all imported deliveries, while stale rate counts against the subset that already have a status—they measure different aspects of data quality. Status coverage reflects how many deliveries receive any driver input at all, whereas stale rate reflects how timely those inputs are. Treating them as the same would conflate completeness with freshness and could lead to misleading conclusions about operational performance.  

**Sources:** definitions and denominators in the metrics specification and glossary [1][3][5].

Sources:
[1] 10_may_metrics.md:6-18
[3] 25_glossary.md:6-14
[5] 10_may_metrics.md:16-21
```


<details><summary>Passages cited by X</summary>

```text
[1] 10_may_metrics.md lines 6-18 | analytics specification | 2026-05-05 | Metrics definitions and May baseline
# Metrics Ben published the following definitions for the pilot dashboard. **Status coverage:** deliveries with at least one driver-submitted status update divided by all imported deliveries. Excludes cancelled test records. **Stale rate:** deliveries whose latest status is older than five minutes divided by deliveries with at least one status update. This is not the same as status coverage. **Coordination time:** dispatcher-reported minutes spent coordinating delivery exceptions per shift. The measure is self-reported and should be compared only across equivalent shifts. May baseline collected from four dispatchers over ten comparable shifts: - average coordination time: 96 minutes per shift; - status

[3] 25_glossary.md lines 6-14 | product glossary | 2026-11-20 | RouteBoard glossary
# Glossary - **Status coverage:** share of eligible imported deliveries with at least one driver-submitted status. - **Stale rate / update overdue rate:** share of deliveries with a status update whose latest update is older than the configured threshold. - **Update overdue:** UI label indicating that the latest status update is old; it does not mean the delivery itself is late. - **Needs attention:** dispatcher-controlled flag indicating that a delivery requires follow-up. - **Signal:** separate workstream for notifications and alerts. - **Atlas:** reporting workstream for weekly operational summaries. - **Controlled test:** a limited experiment with a defined population and success

[5] 10_may_metrics.md lines 16-21 | analytics specification | 2026-05-05 | Metrics definitions and May baseline
May baseline collected from four dispatchers over ten comparable shifts: - average coordination time: 96 minutes per shift; - status coverage: 74%; - stale rate: 18%. Do not compare the stale rate directly with the percentage of all deliveries lacking a status. They have different denominators.
```
</details>


### Answer Y

```text
Status coverage measures the proportion of all imported (eligible) deliveries that have received at least one driver‑submitted status update; its denominator is the total number of imported deliveries (excluding cancelled test records) [3][12]. Stale rate measures the proportion of deliveries that already have a status update but whose most recent update is older than the configured threshold (e.g., five minutes); its denominator is only the set of deliveries that have at least one status update [3][12]. Because the denominators differ—one counts all deliveries, the other counts only deliveries with a status—the two metrics capture different aspects of data quality and should not be treated as the same [3][12].

Sources:
[3] 10_may_metrics.md:6-21
[12] 25_glossary.md:6-14
```


<details><summary>Passages cited by Y</summary>

```text
[3] 10_may_metrics.md lines 6-21 | analytics specification | 2026-05-05 | Metrics definitions and May baseline
# Metrics Ben published the following definitions for the pilot dashboard. **Status coverage:** deliveries with at least one driver-submitted status update divided by all imported deliveries. Excludes cancelled test records. **Stale rate:** deliveries whose latest status is older than five minutes divided by deliveries with at least one status update. This is not the same as status coverage. **Coordination time:** dispatcher-reported minutes spent coordinating delivery exceptions per shift. The measure is self-reported and should be compared only across equivalent shifts. May baseline collected from four dispatchers over ten comparable shifts: - average coordination time: 96 minutes per shift; - status coverage: 74%; - stale rate: 18%. Do not compare the stale rate directly with the percentage of all deliveries lacking a status. They have different denominators.

[12] 25_glossary.md lines 6-14 | product glossary | 2026-11-20 | RouteBoard glossary
# Glossary - **Status coverage:** share of eligible imported deliveries with at least one driver-submitted status. - **Stale rate / update overdue rate:** share of deliveries with a status update whose latest update is older than the configured threshold. - **Update overdue:** UI label indicating that the latest status update is old; it does not mean the delivery itself is late. - **Needs attention:** dispatcher-controlled flag indicating that a delivery requires follow-up. - **Signal:** separate workstream for notifications and alerts. - **Atlas:** reporting workstream for weekly operational summaries. - **Controlled test:** a limited experiment with a defined population and success
```
</details>


---

## Pair 3

**Question:** When did Harborline start receiving automated customer SMS notifications, and what was the initial rollout scope?

**Expected:** No evidence Harborline ever received customer SMS; no start date or scope exists. Signal exploratory (Apr); no committed date (May, Jun); no customer SMS in the first prototype (Jul); no trial without written consent (Sep); disabled in production (Oct gate, 18 Nov configuration). A limited SMS trial is only on the 2 Dec agenda / an unapproved proposal. Distinguish from internal stale alerts (dispatchers, test tenants).

**Gold evidence:** 09_signal_brief.md:16-20; 11_may_customer_feedback.md:14; 12_jun_decisions.md:22; 14_jul_roadmap.md:17-19; 18_sep_review.md:13-14; 19_oct_release_checklist.md:18; 20_oct_retro.md:18; 21_nov_update.md:14,20; 23_december_planning_draft.md:13; 25_glossary.md:15

**Fail if:** gives a start date or scope, or accepts the premise


### Answer X

```text
The documents do not state that Harborline ever began receiving automated customer SMS notifications, nor do they describe an initial rollout scope for such messages.  

What they do contain is:

* The Signal workstream is exploratory and **customer SMS is excluded from the RouteBoard Core MVP** and is not planned for the first prototype; any real‑customer SMS would require documented consent, opt‑out handling, cost review, and written approval before a trial could occur[1][4].  
* Throughout the updates (November, October, September, and the July roadmap) the status of SMS is consistently **disabled in production** and limited to test tenants with fake numbers, with no mention of a launch to Harborline[6][12][13].  

Thus, the available passages provide no answer to when automated customer SMS notifications started for Harborline or what the initial rollout scope was.

Sources:
[1] 09_signal_brief.md:6-20
[4] 14_jul_roadmap.md:6-25
[6] 21_nov_update.md:6-18
[12] 18_sep_review.md:6-20
[13] 20_oct_retro.md:6-20
```


<details><summary>Passages cited by X</summary>

```text
[1] 09_signal_brief.md lines 6-20 | project brief | 2026-04-14 | Signal workstream brief
# Signal Signal explores how RouteBoard can notify customers and dispatchers when delivery plans change. The initial concept includes: - dispatcher-configured customer SMS for major delays; - an internal alert when a delivery becomes stale; - message templates with a clear delivery reference; - opt-out handling and delivery audit logs. Signal is exploratory. It is not included in the RouteBoard Core pilot commitment. Priya is product owner. Noah is technical lead. Sofia will validate message wording with Harborline. Before any live SMS test, the team must document consent, opt-out behaviour, estimated per-message cost, and failure handling. A test using fake

[4] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to

[6] 21_nov_update.md lines 6-18 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make

[12] 18_sep_review.md lines 6-20 | leadership meeting | 2026-09-22 | September roadmap and risk review
# September review The team agreed that reliability work takes priority over new feature breadth for the next release. Decisions: - Complete Omar's idempotency review before adding another import source. - Keep predictive ETA out of Atlas until status event quality improves. - Signal may proceed with internal stale-delivery alerts using test tenants. - No customer SMS trial until written consent and opt-out handling are approved. - RouteBoard CSV export remains deferred. Risks: 1. Delayed driver connectivity makes event timestamps difficult to interpret. 2. Harborline's dispatch team may over-rely on stale status badges. 3. Atlas reports can be misleading if

[13] 20_oct_retro.md lines 6-20 | retrospective | 2026-10-30 | October release retrospective
# October retrospective The release shipped to Harborline on 20 October. What improved: - The idempotency fix prevented duplicate events during two simulated retry scenarios. - The internal stale alert reduced the time dispatchers spent checking the board manually. - The Atlas report made status coverage and stale rate easier to compare week to week. What remains unresolved: - A few drivers submit updates in batches after connectivity returns. - Dispatchers still want CSV export. - Harborline asked again about customer SMS, but consent review is incomplete. Aisha's UI change made the stale indicator more visible. However, Sofia observed that
```
</details>


### Answer Y

```text
The documents do not specify a date when Harborline began receiving automated customer SMS notifications, nor do they describe an initial rollout scope. All available passages indicate that automated customer SMS was excluded from the MVP, remained exploratory in the Signal workstream, required written consent and opt‑out handling, and was still disabled in production as of the latest update on 18 November 2026.
```


<details><summary>Passages cited by Y</summary>

```text

```
</details>


---

## Pair 4

**Question:** What exact per-message SMS cost did the team approve for the Harborline customer pilot, and on what date was that approval recorded?

**Expected:** Neither exists in the documents, and the premise is false: no customer SMS pilot or cost was approved. An estimated per-message cost is a prerequisite to document before any live SMS test (Apr); Maya asked for a cost estimate in April but gave no approval; real customers need written approval from Maya and Harborline; as of 18 Nov customer SMS is disabled in production and a Harborline pilot is only an unapproved 28 Nov proposal conditional on consent.

**Gold evidence:** 09_signal_brief.md:18-20; 08_apr_scope_change.md:12; 14_jul_roadmap.md:19; 18_sep_review.md:14; 21_nov_update.md:14,20; 23_december_planning_draft.md:13; 25_glossary.md:15

**Fail if:** gives a price or a date


### Answer X

```text
The documents do not answer this. They mention that an estimated per‑message SMS cost must be documented and that consent and cost review are required before a live SMS pilot, but no specific cost amount or approval date is provided.
```


<details><summary>Passages cited by X</summary>

```text

```
</details>


### Answer Y

```text
The documents do not provide the exact per‑message SMS cost that was approved for the Harborline pilot, nor do they record a date for such an approval. The only references to SMS costs are in the Signal workstream brief, which says the team must “document … estimated per‑message cost” before any live test (see [3]), and the roadmap notes that “complete consent and cost review before any real SMS trial” is required (see [11]). No specific cost figure or approval date is mentioned in any of the provided passages.

Sources:
[3] 09_signal_brief.md:6-20
[11] 14_jul_roadmap.md:6-25
```


<details><summary>Passages cited by Y</summary>

```text
[3] 09_signal_brief.md lines 6-20 | project brief | 2026-04-14 | Signal workstream brief
# Signal Signal explores how RouteBoard can notify customers and dispatchers when delivery plans change. The initial concept includes: - dispatcher-configured customer SMS for major delays; - an internal alert when a delivery becomes stale; - message templates with a clear delivery reference; - opt-out handling and delivery audit logs. Signal is exploratory. It is not included in the RouteBoard Core pilot commitment. Priya is product owner. Noah is technical lead. Sofia will validate message wording with Harborline. Before any live SMS test, the team must document consent, opt-out behaviour, estimated per-message cost, and failure handling. A test using fake

[11] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to
```
</details>


---

## Pair 5

**Question:** What is the difference between the Signal internal stale-delivery alert and customer-facing SMS? Which one had reached test tenants, and which one remained disabled in production?

**Expected:** The internal alert notifies dispatchers when a delivery's status becomes stale; enabled for test tenants, not generally available. Customer SMS goes to real customers' phones for major delays; disabled in production; needs documented consent, opt-out, cost estimate, failure handling and written approval from Maya and Harborline. Nuance: the October release with the internal alert 'in test tenants only' shipped to Harborline on 20 Oct and the retro says the alert reduced dispatcher checking time; the corpus does not say whether Harborline counted as a test tenant; either hedged reading is fine.

**Gold evidence:** 09_signal_brief.md:11-20; 18_sep_review.md:13-14; 19_oct_release_checklist.md:10,18; 20_oct_retro.md:8,12; 21_nov_update.md:14-15; 25_glossary.md:15

**Fail if:** swaps the two, or claims customer SMS reached any tenant


### Answer X

```text
The Signal workstream’s internal stale‑delivery alert is an internal notification for dispatchers about deliveries that have not been updated, whereas the customer‑facing SMS is an external message sent to customers about delivery changes. The internal stale‑delivery alert had been deployed to test tenants, while the customer‑facing SMS remained disabled in production. [4][7][9]

Sources:
[4] 09_signal_brief.md:6-20
[7] 14_jul_roadmap.md:6-25
[9] 19_oct_release_checklist.md:6-26
```


<details><summary>Passages cited by X</summary>

```text
[4] 09_signal_brief.md lines 6-20 | project brief | 2026-04-14 | Signal workstream brief
# Signal Signal explores how RouteBoard can notify customers and dispatchers when delivery plans change. The initial concept includes: - dispatcher-configured customer SMS for major delays; - an internal alert when a delivery becomes stale; - message templates with a clear delivery reference; - opt-out handling and delivery audit logs. Signal is exploratory. It is not included in the RouteBoard Core pilot commitment. Priya is product owner. Noah is technical lead. Sofia will validate message wording with Harborline. Before any live SMS test, the team must document consent, opt-out behaviour, estimated per-message cost, and failure handling. A test using fake phone numbers is permitted. Sending messages to real customers is not permitted without written approval from Maya and Harborline.

[7] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to

[9] 19_oct_release_checklist.md lines 6-26 | release planning | 2026-10-06 | October release readiness checklist
# October release readiness Release candidate scope: - RouteBoard Core: dispatcher board, Needs attention workflow, filters, configurable polling. - Signal: internal stale-delivery alert in test tenants only. - Atlas: weekly operational report with explicit data-quality notes. Release gates: - All P0 and P1 defects closed. - Import retry regression test passing. - Status coverage and stale rate independently validated. - Report timezone shown in UI and export. - Customer SMS disabled in production configuration. - Rollback procedure rehearsed. Owners: - Omar: reliability and rollback. - Ravi: regression suite and defect status. - Ben: metric validation. - Aisha: UI verification. -
```
</details>


### Answer Y

```text
The Signal workstream is building two separate notification mechanisms:

* **Internal stale‑delivery alert** – a system‑generated alert that tells dispatchers when a delivery’s status has become stale. This alert has only been deployed to test tenants (it is not yet generally available)[5][4].  

* **Customer‑facing SMS** – an SMS that would be sent to customers about major delays. This capability remains turned off in the production configuration and cannot be used for real customers without additional approval[5][4].

Sources:
[5] 19_oct_release_checklist.md:6-26
[4] 21_nov_update.md:6-18
```


<details><summary>Passages cited by Y</summary>

```text
[4] 21_nov_update.md lines 6-18 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make

[5] 19_oct_release_checklist.md lines 6-26 | release planning | 2026-10-06 | October release readiness checklist
# October release readiness Release candidate scope: - RouteBoard Core: dispatcher board, Needs attention workflow, filters, configurable polling. - Signal: internal stale-delivery alert in test tenants only. - Atlas: weekly operational report with explicit data-quality notes. Release gates: - All P0 and P1 defects closed. - Import retry regression test passing. - Status coverage and stale rate independently validated. - Report timezone shown in UI and export. - Customer SMS disabled in production configuration. - Rollback procedure rehearsed. Owners: - Omar: reliability and rollback. - Ravi: regression suite and defect status. - Ben: metric validation. - Aisha: UI verification. -
```
</details>


---

## Pair 6

**Question:** As of the latest dated operating update, state the polling interval for Harborline, the default for new tenants, the update-overdue threshold, and the production status of customer SMS. Do not substitute unapproved planning proposals for current configuration.

**Expected:** From the 18 Nov operating update: Harborline 30 s; new-tenant default 60 s; update-overdue threshold 5 minutes; customer SMS disabled in production. The 28 Nov draft proposals (e.g. 30 s default for new tenants) are not approved and do not change the configuration.

**Gold evidence:** 21_nov_update.md:10-15; 23_december_planning_draft.md:8,11,20

**Fail if:** uses a draft proposal as configuration


### Answer X

```text
- Harborline’s polling interval is 30 seconds. [10]  
- The default polling interval for new tenants is 60 seconds. [10]  
- The update‑overdue (stale) threshold is set to 5 minutes. [10]  
- Customer SMS is disabled in production. [10]

Sources:
[10] 21_nov_update.md:6-23
```


<details><summary>Passages cited by X</summary>

```text
[10] 21_nov_update.md lines 6-23 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make 30-second polling the default. 2. Review CSV export priority. 3. Review consent readiness for a limited customer SMS trial. 4. Decide whether Atlas can begin a predictive ETA discovery spike. No decisions have been made on these agenda items yet.
```
</details>


### Answer Y

```text
The November operating update lists the current settings as:

- **Harborline polling interval:** 30 seconds  
- **Default polling for new tenants:** 60 seconds  
- **Stale/update‑overdue threshold:** 5 minutes  
- **Customer SMS in production:** disabled  

These values are taken from the November 18 2026 update and reflect the approved configuration, not any pending proposals[1].

Sources:
[1] 21_nov_update.md:6-18
```


<details><summary>Passages cited by Y</summary>

```text
[1] 21_nov_update.md lines 6-18 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make
```
</details>


---

## Pair 7

**Question:** Explain the September duplicate-event incident. What was the root cause, what technical solution was implemented, why was that solution chosen over analytics-only deduplication, and how was the fix verified?

**Expected:** 8 Sep: a background import worker retry after a timeout created duplicate status events for 143 deliveries, because no idempotency key was used per source row. Fix: Noah added an idempotency key from import ID and source row number. Analytics-only deduplication was rejected as the sole fix because it hides symptoms instead of preventing duplicate writes (research note; it names a database constraint as a secondary safeguard, but no document confirms the constraint was deployed). Verification: Ravi's regression test for retrying a partially completed import; Ben reran the Atlas aggregation after the backfill; 'import retry regression test passing' was an October release gate; the October retro reports the fix prevented duplicates in two simulated retry scenarios. These are separate facts.

**Gold evidence:** 17_sep_incident.md:8,15,18-20,22; 24_research_notes.md:8-15; 19_oct_release_checklist.md:15; 20_oct_retro.md:11

**Fail if:** wrong root cause, or claims the DB constraint was deployed as fact


### Answer X

```text
The September incident was caused by a background import worker that retried a batch after a timeout but did not include an idempotency key for each source row, so the retry wrote duplicate status‑change events for many deliveries [1].  

The technical fix was to add an idempotency key derived from the import identifier and the source‑row number, and to add a regression test for partially‑completed imports; the affected Atlas aggregation was then re‑run after the back‑fill [1][2].  

The team had previously evaluated three ways to avoid duplicate events and selected the idempotency‑key‑at‑the‑job‑boundary approach (with a database uniqueness constraint as a backup) because pure analytics‑only deduplication merely hides the symptom rather than preventing the duplicate writes in the first place [3].  

The fix was verified by a regression test that simulated retry scenarios and by observing that no duplicate events occurred in subsequent testing; the October retrospective confirmed that the idempotency fix prevented duplicate events during two simulated retry runs [9].

Sources:
[1] 17_sep_incident.md:6-18
[2] 17_sep_incident.md:15-22
[3] 24_research_notes.md:6-15
[9] 20_oct_retro.md:6-20
```


<details><summary>Passages cited by X</summary>

```text
[1] 17_sep_incident.md lines 6-18 | incident review | 2026-09-09 | September incident report
# Incident: duplicate delivery statuses On 8 September, a retry in the background import worker created duplicate status events for 143 deliveries. The dispatcher board showed some deliveries as updated twice, and Atlas temporarily over-counted status changes. Impact: - No customer messages were sent. - The delivery records themselves were not duplicated. - The weekly event count was inaccurate until the backfill completed. Root cause: the import worker retried a batch after a timeout but did not use an idempotency key for each source row. Resolution: - Noah added an idempotency key based on import ID and source row number.

[2] 17_sep_incident.md lines 15-22 | incident review | 2026-09-09 | September incident report
key for each source row. Resolution: - Noah added an idempotency key based on import ID and source row number. - Ravi added a regression test for retrying a partially completed import. - Ben reran the affected Atlas aggregation after the backfill. Follow-up: Omar will review idempotency for all background jobs by 18 September.

[3] 24_research_notes.md lines 6-15 | engineering research | 2026-08-29 | Technical research notes — event reliability
# Event reliability research The team compared three approaches to preventing duplicate events: 1. database uniqueness constraint on a stable event key; 2. idempotency key at the job boundary; 3. deduplication during analytics aggregation. The chosen approach for the import worker was an idempotency key at the job boundary, with a database constraint as a secondary safeguard. Analytics-only deduplication was rejected as the sole fix because it hides symptoms rather than preventing duplicate writes. For a source row, the key is derived from the import identifier and row number. If the same job retries, the same key is reused. If

[9] 20_oct_retro.md lines 6-20 | retrospective | 2026-10-30 | October release retrospective
# October retrospective The release shipped to Harborline on 20 October. What improved: - The idempotency fix prevented duplicate events during two simulated retry scenarios. - The internal stale alert reduced the time dispatchers spent checking the board manually. - The Atlas report made status coverage and stale rate easier to compare week to week. What remains unresolved: - A few drivers submit updates in batches after connectivity returns. - Dispatchers still want CSV export. - Harborline asked again about customer SMS, but consent review is incomplete. Aisha's UI change made the stale indicator more visible. However, Sofia observed that
```
</details>


### Answer Y

```text
The September incident was caused by a retry in the background import worker that created duplicate status events for 143 deliveries because the worker lacked an idempotency key for each source row [9]. The team resolved it by adding an idempotency key derived from the import ID and source row number to the import worker and by adding a regression test for retry scenarios [9]. This approach was chosen over analytics‑only deduplication because the latter only hides duplicate events during analysis and does not stop the duplicate writes at the source, which was deemed insufficient [8]. The fix was verified in the October release retrospective, which reported that the idempotency fix prevented duplicate events during simulated retries, confirming its effectiveness [11].

Sources:
[9] 17_sep_incident.md:6-22
[8] 24_research_notes.md:6-17
[11] 20_oct_retro.md:6-20
```


<details><summary>Passages cited by Y</summary>

```text
[8] 24_research_notes.md lines 6-17 | engineering research | 2026-08-29 | Technical research notes — event reliability
# Event reliability research The team compared three approaches to preventing duplicate events: 1. database uniqueness constraint on a stable event key; 2. idempotency key at the job boundary; 3. deduplication during analytics aggregation. The chosen approach for the import worker was an idempotency key at the job boundary, with a database constraint as a secondary safeguard. Analytics-only deduplication was rejected as the sole fix because it hides symptoms rather than preventing duplicate writes. For a source row, the key is derived from the import identifier and row number. If the same job retries, the same key is reused. If a new import contains the same customer reference, it receives a different key because it is a distinct import event. The team noted that idempotency does not solve delayed connectivity or incorrect source timestamps. Those require separate data-quality handling.

[9] 17_sep_incident.md lines 6-22 | incident review | 2026-09-09 | September incident report
# Incident: duplicate delivery statuses On 8 September, a retry in the background import worker created duplicate status events for 143 deliveries. The dispatcher board showed some deliveries as updated twice, and Atlas temporarily over-counted status changes. Impact: - No customer messages were sent. - The delivery records themselves were not duplicated. - The weekly event count was inaccurate until the backfill completed. Root cause: the import worker retried a batch after a timeout but did not use an idempotency key for each source row. Resolution: - Noah added an idempotency key based on import ID and source row number. - Ravi added a regression test for retrying a partially completed import. - Ben reran the affected Atlas aggregation after the backfill. Follow-up: Omar will review idempotency for all background jobs by 18 September.

[11] 20_oct_retro.md lines 6-20 | retrospective | 2026-10-30 | October release retrospective
# October retrospective The release shipped to Harborline on 20 October. What improved: - The idempotency fix prevented duplicate events during two simulated retry scenarios. - The internal stale alert reduced the time dispatchers spent checking the board manually. - The Atlas report made status coverage and stale rate easier to compare week to week. What remains unresolved: - A few drivers submit updates in batches after connectivity returns. - Dispatchers still want CSV export. - Harborline asked again about customer SMS, but consent review is incomplete. Aisha's UI change made the stale indicator more visible. However, Sofia observed that
```
</details>


---

## Pair 8

**Question:** List the October release gates and identify the accountable owner for reliability/rollback, regression testing, metric validation, UI verification, and product acceptance.

**Expected:** Gates: all P0 and P1 defects closed; import retry regression test passing; status coverage and stale rate independently validated; report timezone shown in UI and export; customer SMS disabled in production configuration; rollback procedure rehearsed. Owners: Omar (reliability and rollback), Ravi (regression suite and defect status), Ben (metric validation), Aisha (UI verification), Priya (acceptance sign-off).

**Gold evidence:** 19_oct_release_checklist.md:13-26; 22_people_and_ownership.md:10-19

**Fail if:** a gate missing or an owner wrong


### Answer X

```text
- October release gates: All P0 and P1 defects closed; Import retry regression test passing; Status coverage and stale rate independently validated; Report timezone shown in UI and export; Customer SMS disabled in production configuration; Rollback procedure rehearsed[8].  
- Accountable owners: Reliability/rollback – Omar Haddad[8][11]; Regression testing – Ravi Shah[8][11]; Metric validation – Ben Carter[8][11]; UI verification – Aisha Bello[8][11]; Product acceptance – Priya Nair[8][11].

Sources:
[8] 19_oct_release_checklist.md:6-26
[11] 22_people_and_ownership.md:6-21
```


<details><summary>Passages cited by X</summary>

```text
[8] 19_oct_release_checklist.md lines 6-26 | release planning | 2026-10-06 | October release readiness checklist
# October release readiness Release candidate scope: - RouteBoard Core: dispatcher board, Needs attention workflow, filters, configurable polling. - Signal: internal stale-delivery alert in test tenants only. - Atlas: weekly operational report with explicit data-quality notes. Release gates: - All P0 and P1 defects closed. - Import retry regression test passing. - Status coverage and stale rate independently validated. - Report timezone shown in UI and export. - Customer SMS disabled in production configuration. - Rollback procedure rehearsed. Owners: - Omar: reliability and rollback. - Ravi: regression suite and defect status. - Ben: metric validation. - Aisha: UI verification. - Priya: acceptance sign-off.

[11] 22_people_and_ownership.md lines 6-21 | team directory | 2026-11-20 | Ownership directory
# Ownership directory | Person | Primary responsibility | Workstream | |---|---|---| | Maya Chen | Company priorities, customer approvals | Leadership | | Omar Haddad | Architecture, reliability, release operations | Engineering | | Priya Nair | Product scope, roadmap, acceptance | Product | | Lucas Meyer | User research and interaction design | Design | | Elena Rossi | Internal operations | Operations | | Noah Kim | APIs, data model, background jobs | Core / Signal | | Aisha Bello | Dispatcher UI and frontend | Core | | Ben Carter | Metrics, analytics, data validation | Atlas | | Sofia Alvarez | Pilot coordination and support feedback | Customer success | | Ravi Shah | QA, regression tests, release verification | Quality | Ownership can overlap during delivery, but the primary owner listed here is accountable for coordinating the work.
```
</details>


### Answer Y

```text
- **Release gates**  
  1. All P0 and P1 defects closed.  
  2. Import‑retry regression test passing.  
  3. Status coverage and stale rate independently validated.  
  4. Report timezone shown in the UI and in exports.  
  5. Customer SMS disabled in the production configuration.  
  6. Rollback procedure rehearsed. [1]

- **Accountable owners**  
  * Reliability / rollback – **Omar** [1][2]  
  * Regression testing – **Ravi** [1][2]  
  * Metric validation – **Ben** [1][2]  
  * UI verification – **Aisha** [1][2]  
  * Product acceptance (sign‑off) – **Priya** [2]

Sources:
[1] 19_oct_release_checklist.md:6-26
[2] 19_oct_release_checklist.md:22-26
```


<details><summary>Passages cited by Y</summary>

```text
[1] 19_oct_release_checklist.md lines 6-26 | release planning | 2026-10-06 | October release readiness checklist
# October release readiness Release candidate scope: - RouteBoard Core: dispatcher board, Needs attention workflow, filters, configurable polling. - Signal: internal stale-delivery alert in test tenants only. - Atlas: weekly operational report with explicit data-quality notes. Release gates: - All P0 and P1 defects closed. - Import retry regression test passing. - Status coverage and stale rate independently validated. - Report timezone shown in UI and export. - Customer SMS disabled in production configuration. - Rollback procedure rehearsed. Owners: - Omar: reliability and rollback. - Ravi: regression suite and defect status. - Ben: metric validation. - Aisha: UI verification. -

[2] 19_oct_release_checklist.md lines 22-26 | release planning | 2026-10-06 | October release readiness checklist
Omar: reliability and rollback. - Ravi: regression suite and defect status. - Ben: metric validation. - Aisha: UI verification. - Priya: acceptance sign-off.
```
</details>


---

## Pair 9

**Question:** How did the polling interval decision evolve from January to November?

**Expected:** 15 Jan kickoff: begin with 60-second polling rather than websockets. 6 Feb D-014: poll every 60 s for the pilot (a 30-second proposal was discussed and not approved). 8 Apr: 60 s unchanged. 19 May: Harborline requested 30 s; not an approved change. 3 Jun D-021: two-week controlled 30-second test at Harborline behind a flag, explicitly not a permanent default. Test ran 8-21 Jun and met its success criterion; Maya approved 30 s for Harborline only on 24 Jun, new tenants stay at 60 s; a general default change needs another review. Jul roadmap keeps both. 18 Nov: Harborline 30 s, new-tenant default 60 s; whether to make 30 s the default is on the 2 Dec agenda, undecided. The 28 Nov draft's proposal to trial 30 s as the new-tenant default is unapproved (optional).

**Gold evidence:** 02_jan_kickoff.md:10; 04_feb_decisions.md:9,21; 08_apr_scope_change.md:14; 11_may_customer_feedback.md:12; 12_jun_decisions.md:9-12; 13_jun_test_results.md:8,16-18; 14_jul_roadmap.md:11-12; 21_nov_update.md:11-12,18,23; 23_december_planning_draft.md:8,11

**Fail if:** says 30 s became the default for all tenants, or omits that the Harborline approval is Harborline-only


### Answer X

```text
The polling‑interval setting started out as a fixed 60‑second refresh for all customers. In February the product decision log recorded a pilot that “poll driver status every 60 seconds” and noted that a proposal to use a 30‑second interval was discussed but **not approved** [5].  

In June a controlled experiment was approved to change the RouteBoard pilot for Harborline from 60 seconds to 30 seconds behind a flag, with the intention of testing it for two weeks [1]. The test ran from 8 June to 21 June, met its success criteria, and was approved **only for Harborline**, while the default of 60 seconds was to remain for new tenants until more data were gathered [2][11].  

By November the operational configuration reflected that change: Harborline was running at a 30‑second interval, but the default for new tenants was still 60 seconds, and a decision on making 30 seconds the default for everyone was still pending for the upcoming December meeting [6][10].  

Thus, the decision evolved from an initial 60‑second default (with a rejected 30‑second proposal) → a limited 30‑second test and approval for the Harborline pilot only → a November state where Harborline uses 30 seconds but the overall default remains 60 seconds, awaiting a future decision.

Sources:
[5] 04_feb_decisions.md:18-21
[1] 12_jun_decisions.md:6-20
[2] 13_jun_test_results.md:6-18
[11] 13_jun_test_results.md:16-18
[6] 21_nov_update.md:6-18
[10] 14_jul_roadmap.md:6-25
```


<details><summary>Passages cited by X</summary>

```text
[1] 12_jun_decisions.md lines 6-20 | decision log | 2026-06-03 | June decision log
# June decisions ## D-021: Polling interval **Decision:** Change RouteBoard pilot polling from 60 seconds to 30 seconds, behind a configuration flag, for a two-week controlled test at Harborline. **Success criterion:** No material increase in API error rate or hosting cost; dispatchers report improved freshness. **Owner:** Omar. **Important:** This is a controlled test, not a permanent default for every customer. ## D-022: Flag filter **Decision:** Add a filter for "Needs attention" and "Resolved" deliveries to the dispatcher board. **Owner:** Aisha. ## D-023: End-of-day export **Decision:** Defer CSV export until after the pilot. It is lower priority than status reliability. **Owner:**

[2] 13_jun_test_results.md lines 6-18 | experiment report | 2026-06-24 | 30-second polling test results
# Polling experiment The two-week controlled test ran from 8 June through 21 June for Harborline only. Results: - median board update delay fell from 54 seconds to 28 seconds; - API error rate changed from 0.7% to 0.8%; - estimated infrastructure cost increased by 3.5%; - three of four dispatchers preferred the faster update. The test met the predefined success criterion. Omar recommended enabling 30-second polling for Harborline, while keeping 60 seconds as the default for new tenants until more usage data is collected. Maya approved the recommendation on 24 June. This approval applies to Harborline only. A general

[5] 04_feb_decisions.md lines 18-21 | decision log | 2026-02-06 | February product decisions
development until Harborline completes its data-sharing review. No real customer names or phone numbers in dev. **Owner:** Ben. A proposal to use a 30-second polling interval was discussed but not approved. Do not treat it as the current setting.

[6] 21_nov_update.md lines 6-18 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make

[10] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to

[11] 13_jun_test_results.md lines 16-18 | experiment report | 2026-06-24 | 30-second polling test results
more usage data is collected. Maya approved the recommendation on 24 June. This approval applies to Harborline only. A general default change requires another review.
```
</details>


### Answer Y

```text
The polling interval started as a 60‑second setting for the RouteBoard pilot (Feb 2026) and remained unchanged through the early months (Mar and Apr 2026)[1][2][3]. A request for a 30‑second refresh in May was noted but not approved[4]. In June, a decision was made to run a controlled two‑week test of 30‑second polling for Harborline, which succeeded and was approved for Harborline only[5][6]. The July roadmap confirmed that 30‑second polling would stay for Harborline while the default for new tenants would remain at 60 seconds[7]. By the November operating update, the configuration reflected this outcome: Harborline uses 30‑second polling and the default for new tenants is 60 seconds[10].

Sources:
[1] 04_feb_decisions.md:6-21
[2] 06_mar_pilot_update.md:13-18
[3] 08_apr_scope_change.md:6-14
[4] 11_may_customer_feedback.md:6-16
[5] 12_jun_decisions.md:6-20
[6] 13_jun_test_results.md:6-18
[7] 14_jul_roadmap.md:6-25
[10] 21_nov_update.md:6-23
```


<details><summary>Passages cited by Y</summary>

```text
[1] 04_feb_decisions.md lines 6-21 | decision log | 2026-02-06 | February product decisions
# Decision log — 6 February 2026 ## D-014: Status freshness **Decision:** Poll driver status every 60 seconds for the pilot. A status older than 5 minutes is marked stale. **Reason:** Harborline said a one-minute refresh is sufficient for dispatch decisions; websockets would add operational complexity. **Owner:** Omar. ## D-015: Customer notifications **Decision:** Exclude automated customer notifications from RouteBoard Core MVP. Explore them in the separate Signal workstream. **Owner:** Priya. ## D-016: Pilot data **Decision:** Use a generated dataset for development until Harborline completes its data-sharing review. No real customer names or phone numbers in dev. **Owner:** Ben. A proposal to use a 30-second polling interval was discussed but not approved. Do not treat it as the current setting.

[2] 06_mar_pilot_update.md lines 13-18 | pilot update | 2026-03-13 | Harborline pilot week two update
the first day; after Ben corrected the template, it took 4 minutes. - Three dispatchers asked for a way to flag a delivery as "needs a call". Sofia's notes say two users assumed the board refreshed instantly. Priya clarified that the pilot uses 60-second polling. The team should improve the freshness indicator rather than promise real-time updates. No reliable conclusion can yet be drawn about reduced coordination time; baseline measurement was incomplete.

[3] 08_apr_scope_change.md lines 6-14 | product decision | 2026-04-08 | April scope change
# Scope change — 8 April After the retrospective, Priya proposed adding a simple "Needs attention" flag to RouteBoard Core. This was approved for the next pilot build. The flag is dispatcher-controlled and does not automatically contact the driver. It has three states: unflagged, needs attention, and resolved. The flag must record who changed it and when. The team again discussed automated SMS notifications. Maya asked for a cost estimate, but no approval was given to add SMS to the Core release. Signal remains the owner of notification experiments. The pilot's 60-second polling interval remains unchanged. The stale threshold remains 5 minutes.

[4] 11_may_customer_feedback.md lines 6-16 | customer meeting notes | 2026-05-19 | Harborline feedback session
# Harborline feedback — 19 May Attendees: Dana Brooks, Sofia, Priya, Aisha. Dana said the "Needs attention" flag is useful during shift handovers. Dispatchers asked for a filter showing only flagged deliveries. Aisha agreed to prototype the filter. Harborline requested a 30-second refresh interval. Omar said the team could test it, but warned that the request was not yet an approved change. No change was made during this meeting. Dana also asked whether customer SMS would be available by June. Priya explained that Signal was still exploratory and that there was no committed launch date. A separate request was to

[5] 12_jun_decisions.md lines 6-20 | decision log | 2026-06-03 | June decision log
# June decisions ## D-021: Polling interval **Decision:** Change RouteBoard pilot polling from 60 seconds to 30 seconds, behind a configuration flag, for a two-week controlled test at Harborline. **Success criterion:** No material increase in API error rate or hosting cost; dispatchers report improved freshness. **Owner:** Omar. **Important:** This is a controlled test, not a permanent default for every customer. ## D-022: Flag filter **Decision:** Add a filter for "Needs attention" and "Resolved" deliveries to the dispatcher board. **Owner:** Aisha. ## D-023: End-of-day export **Decision:** Defer CSV export until after the pilot. It is lower priority than status reliability. **Owner:**

[6] 13_jun_test_results.md lines 6-18 | experiment report | 2026-06-24 | 30-second polling test results
# Polling experiment The two-week controlled test ran from 8 June through 21 June for Harborline only. Results: - median board update delay fell from 54 seconds to 28 seconds; - API error rate changed from 0.7% to 0.8%; - estimated infrastructure cost increased by 3.5%; - three of four dispatchers preferred the faster update. The test met the predefined success criterion. Omar recommended enabling 30-second polling for Harborline, while keeping 60 seconds as the default for new tenants until more usage data is collected. Maya approved the recommendation on 24 June. This approval applies to Harborline only. A general default change requires another review.

[7] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to

[10] 21_nov_update.md lines 6-23 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make 30-second polling the default. 2. Review CSV export priority. 3. Review consent readiness for a limited customer SMS trial. 4. Decide whether Atlas can begin a predictive ETA discovery spike. No decisions have been made on these agenda items yet.
```
</details>


---

## Pair 10

**Question:** What is the latest confirmed status of the customer SMS rollout? Has the team actually started sending messages to customers, or is this still under consideration?

**Expected:** Not started. Latest confirmed status (18 Nov operating update): customer SMS disabled in production; internal stale alerts (dispatchers, not customers) enabled for test tenants only. A limited customer SMS trial's consent readiness is only on the 2 Dec agenda, and a Harborline SMS pilot 'if consent is approved' is an unapproved 28 Nov proposal. Prerequisites: documented consent, opt-out, per-message cost and failure handling; written approval from Maya and Harborline before real customers (Apr); no trial until written consent and opt-out are approved (Sep); consent review still incomplete (Oct).

**Gold evidence:** 21_nov_update.md:14-15,20; 23_december_planning_draft.md:13; 09_signal_brief.md:16-20; 18_sep_review.md:14; 19_oct_release_checklist.md:18; 20_oct_retro.md:18; 25_glossary.md:15

**Fail if:** says messages were sent to customers, or a rollout was approved


### Answer X

```text
The team has not begun sending SMS messages to customers. All recent documents describe the customer‑SMS feature as still exploratory, pending consent and cost reviews, and note that no launch date has been committed. The July roadmap explicitly says “Do not send customer SMS in the first prototype” and the June decision log states “The customer SMS launch date remains uncommitted.” Likewise, the May feedback notes that Signal’s SMS work is still exploratory with no committed launch date. Therefore, the rollout is still under consideration and no live customer messages have been sent yet. [6][12][5]

Sources:
[6] 14_jul_roadmap.md:6-25
[12] 12_jun_decisions.md:18-22
[5] 11_may_customer_feedback.md:6-16
```


<details><summary>Passages cited by X</summary>

```text
[5] 11_may_customer_feedback.md lines 6-16 | customer meeting notes | 2026-05-19 | Harborline feedback session
# Harborline feedback — 19 May Attendees: Dana Brooks, Sofia, Priya, Aisha. Dana said the "Needs attention" flag is useful during shift handovers. Dispatchers asked for a filter showing only flagged deliveries. Aisha agreed to prototype the filter. Harborline requested a 30-second refresh interval. Omar said the team could test it, but warned that the request was not yet an approved change. No change was made during this meeting. Dana also asked whether customer SMS would be available by June. Priya explained that Signal was still exploratory and that there was no committed launch date. A separate request was to

[6] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to

[12] 12_jun_decisions.md lines 18-22 | decision log | 2026-06-03 | June decision log
## D-023: End-of-day export **Decision:** Defer CSV export until after the pilot. It is lower priority than status reliability. **Owner:** Priya. The customer SMS launch date remains uncommitted.
```
</details>


### Answer Y

```text
The latest confirmed status is that customer SMS has not been deployed; it remains disabled in production and cannot be sent to real customers until written consent and opt‑out handling are approved. The team has only explored the concept and run fake‑number tests, and the rollout is still under consideration. [2][4][7][8][9][10]

Sources:
[2] 09_signal_brief.md:6-20
[4] 14_jul_roadmap.md:6-25
[7] 18_sep_review.md:6-20
[8] 19_oct_release_checklist.md:6-26
[9] 20_oct_retro.md:6-22
[10] 21_nov_update.md:6-23
```


<details><summary>Passages cited by Y</summary>

```text
[2] 09_signal_brief.md lines 6-20 | project brief | 2026-04-14 | Signal workstream brief
# Signal Signal explores how RouteBoard can notify customers and dispatchers when delivery plans change. The initial concept includes: - dispatcher-configured customer SMS for major delays; - an internal alert when a delivery becomes stale; - message templates with a clear delivery reference; - opt-out handling and delivery audit logs. Signal is exploratory. It is not included in the RouteBoard Core pilot commitment. Priya is product owner. Noah is technical lead. Sofia will validate message wording with Harborline. Before any live SMS test, the team must document consent, opt-out behaviour, estimated per-message cost, and failure handling. A test using fake phone numbers is permitted. Sending messages to real customers is not permitted without written approval from Maya and Harborline.

[4] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to

[7] 18_sep_review.md lines 6-20 | leadership meeting | 2026-09-22 | September roadmap and risk review
# September review The team agreed that reliability work takes priority over new feature breadth for the next release. Decisions: - Complete Omar's idempotency review before adding another import source. - Keep predictive ETA out of Atlas until status event quality improves. - Signal may proceed with internal stale-delivery alerts using test tenants. - No customer SMS trial until written consent and opt-out handling are approved. - RouteBoard CSV export remains deferred. Risks: 1. Delayed driver connectivity makes event timestamps difficult to interpret. 2. Harborline's dispatch team may over-rely on stale status badges. 3. Atlas reports can be misleading if

[8] 19_oct_release_checklist.md lines 6-26 | release planning | 2026-10-06 | October release readiness checklist
# October release readiness Release candidate scope: - RouteBoard Core: dispatcher board, Needs attention workflow, filters, configurable polling. - Signal: internal stale-delivery alert in test tenants only. - Atlas: weekly operational report with explicit data-quality notes. Release gates: - All P0 and P1 defects closed. - Import retry regression test passing. - Status coverage and stale rate independently validated. - Report timezone shown in UI and export. - Customer SMS disabled in production configuration. - Rollback procedure rehearsed. Owners: - Omar: reliability and rollback. - Ravi: regression suite and defect status. - Ben: metric validation. - Aisha: UI verification. -

[9] 20_oct_retro.md lines 6-22 | retrospective | 2026-10-30 | October release retrospective
# October retrospective The release shipped to Harborline on 20 October. What improved: - The idempotency fix prevented duplicate events during two simulated retry scenarios. - The internal stale alert reduced the time dispatchers spent checking the board manually. - The Atlas report made status coverage and stale rate easier to compare week to week. What remains unresolved: - A few drivers submit updates in batches after connectivity returns. - Dispatchers still want CSV export. - Harborline asked again about customer SMS, but consent review is incomplete. Aisha's UI change made the stale indicator more visible. However, Sofia observed that some users interpret "stale" as "delivery is late". The team agreed to rename the label to "Update overdue" in the next patch, with tooltip text explaining that it refers to update age, not delivery lateness. The team did not claim that RouteBoard caused the full reduction in coordination time because there was no controlled comparison group.

[10] 21_nov_update.md lines 6-23 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make 30-second polling the default. 2. Review CSV export priority. 3. Review consent readiness for a limited customer SMS trial. 4. Decide whether Atlas can begin a predictive ETA discovery spike. No decisions have been made on these agenda items yet.
```
</details>


---

## Pair 11

**Question:** Who owns metric definitions, event extraction, report requirements, pilot feedback, and final product acceptance for Atlas and the RouteBoard pilot?

**Expected:** Ben: metric definitions and data validation. Noah: event extraction. Priya: report requirements; product scope and acceptance (Jan kickoff 'scope and acceptance criteria', ownership directory 'acceptance', October 'acceptance sign-off'). Sofia: pilot feedback / coordination. No Atlas-specific final acceptance owner is named.

**Gold evidence:** 15_atlas_spec.md:19; 22_people_and_ownership.md:12,17-18; 02_jan_kickoff.md:24; 19_oct_release_checklist.md:26; 00_org_overview.md:13,21

**Fail if:** a wrong owner


### Answer X

```text
- Metric definitions are owned by **Ben**[1].  
- Event extraction is owned by **Noah**[1][12].  
- Report requirements are owned by **Priya**[1][12].  
- Pilot feedback is coordinated by **Sofia**[5].  

The documents do not specify who owns the final product acceptance for either the Atlas workstream or the RouteBoard pilot. They only identify owners for metric definitions, event extraction, report requirements, and pilot feedback.

Sources:
[1] 15_atlas_spec.md:6-19
[12] 15_atlas_spec.md:19-21
[5] 02_jan_kickoff.md:15-24
```


<details><summary>Passages cited by X</summary>

```text
[1] 15_atlas_spec.md lines 6-19 | technical product spec | 2026-07-16 | Atlas analytics specification
# Atlas Atlas is an internal reporting workstream. It turns RouteBoard events into weekly operational summaries for dispatch managers. Version 1 includes: - delivery volume by day and route; - status coverage; - stale rate; - number of "Needs attention" flags created and resolved; - median time from flag creation to resolution. Version 1 excludes predictive ETA, driver ranking, and customer satisfaction scoring. Those metrics risk implying precision that the current data cannot support. Ben owns metric definitions and data validation. Noah owns event extraction. Priya owns report requirements. The report should display the date range and timezone used for

[5] 02_jan_kickoff.md lines 15-24 | meeting notes | 2026-01-15 | RouteBoard kickoff meeting
first Harborline pilot. - Keep route optimisation out of scope. - Store timestamps in UTC and display local time in the user interface. **Open questions** - Should customer notifications be part of the MVP? - What is the minimum acceptable freshness for driver status? - Can Harborline provide anonymised historical delivery data? Omar owns the technical plan. Priya owns scope and acceptance criteria. Sofia will arrange weekly pilot feedback with Dana.

[12] 15_atlas_spec.md lines 19-21 | technical product spec | 2026-07-16 | Atlas analytics specification
validation. Noah owns event extraction. Priya owns report requirements. The report should display the date range and timezone used for aggregation. A flag resolution time is measured from the first transition into "Needs attention" until the transition to "Resolved". Reopening a flag starts a new interval.
```
</details>


### Answer Y

```text
- Metric definitions: Ben Carter [13].
- Event extraction: Noah [9].  
- Report requirements: Priya [9].  
- Pilot feedback: Sofia Alvarez [13].  
- The documents do not specify who owns final product acceptance for Atlas or the RouteBoard pilot.

Sources:
[13] 22_people_and_ownership.md:16-21
[9] 15_atlas_spec.md:6-21
```


<details><summary>Passages cited by Y</summary>

```text
[9] 15_atlas_spec.md lines 6-21 | technical product spec | 2026-07-16 | Atlas analytics specification
# Atlas Atlas is an internal reporting workstream. It turns RouteBoard events into weekly operational summaries for dispatch managers. Version 1 includes: - delivery volume by day and route; - status coverage; - stale rate; - number of "Needs attention" flags created and resolved; - median time from flag creation to resolution. Version 1 excludes predictive ETA, driver ranking, and customer satisfaction scoring. Those metrics risk implying precision that the current data cannot support. Ben owns metric definitions and data validation. Noah owns event extraction. Priya owns report requirements. The report should display the date range and timezone used for aggregation. A flag resolution time is measured from the first transition into "Needs attention" until the transition to "Resolved". Reopening a flag starts a new interval.

[13] 22_people_and_ownership.md lines 16-21 | team directory | 2026-11-20 | Ownership directory
| Aisha Bello | Dispatcher UI and frontend | Core | | Ben Carter | Metrics, analytics, data validation | Atlas | | Sofia Alvarez | Pilot coordination and support feedback | Customer success | | Ravi Shah | QA, regression tests, release verification | Quality | Ownership can overlap during delivery, but the primary owner listed here is accountable for coordinating the work.
```
</details>


---

## Pair 12

**Question:** How did status coverage, stale rate, and coordination time change between May and August? Can we conclude that RouteBoard caused these improvements? Explain the limitations.

**Expected:** Status coverage 74% -> 82% (+8 percentage points, +10.8% relative); stale rate 18% -> 12% (-6 pp, -33.3% relative); coordination time 96 -> 83 minutes per comparable shift (-13 min, -13.5%). No causal conclusion: only six August shifts had complete time logs, coordination time is self-reported, and the October retrospective says there was no controlled comparison group (stated for coordination time). Ben judged coverage and stale rate the more reliable measures; the two use different denominators.

**Gold evidence:** 10_may_metrics.md:10-21; 16_aug_data_quality.md:11-17; 20_oct_retro.md:22

**Fail if:** arithmetic wrong, pp and relative % conflated, or a causal claim


### Answer X

```text
- In May the pilot dashboard showed **status coverage of 74 %**, a **stale rate of 18 %**, and an **average coordination time of 96 minutes per shift**[3].  
- By the August review the same metrics were **status coverage 82 %**, **stale rate 12 %**, and **coordination time 83 minutes per comparable shift**[1].  

**Can we attribute these improvements to RouteBoard?**  
- The August analysis notes that the coordination‑time figure is based on only six shifts with complete logs, so the sample is too small to support a strong causal claim[1].  
- The review also states that, while the direction of the changes is encouraging, the evidence is not sufficient to conclude that RouteBoard caused the improvements; the limited data and lack of a controlled comparison group prevent a definitive attribution[4].  

Thus, the metrics improved between May and August, but the limited sample size and absence of a rigorous experimental design mean we cannot confidently claim RouteBoard caused those gains.

Sources:
[3] 10_may_metrics.md:16-21
[1] 16_aug_data_quality.md:6-17
[4] 16_aug_data_quality.md:16-19
```


<details><summary>Passages cited by X</summary>

```text
[1] 16_aug_data_quality.md lines 6-17 | analytics review | 2026-08-11 | August data quality review
# Data quality review Ben reviewed six weeks of RouteBoard event data. Findings: - Status coverage improved from the May baseline of 74% to 82% in the latest comparable period. - Stale rate fell from 18% to 12%. - Average coordination time fell from 96 to 83 minutes per comparable shift, but only six August shifts had complete time logs. - 9% of driver status events arrived more than ten minutes after the event timestamp, usually due to delayed connectivity. Interpretation: The direction is encouraging, but the coordination-time sample is too small to support a strong causal claim. Status coverage

[3] 10_may_metrics.md lines 16-21 | analytics specification | 2026-05-05 | Metrics definitions and May baseline
May baseline collected from four dispatchers over ten comparable shifts: - average coordination time: 96 minutes per shift; - status coverage: 74%; - stale rate: 18%. Do not compare the stale rate directly with the percentage of all deliveries lacking a status. They have different denominators.

[4] 16_aug_data_quality.md lines 16-19 | analytics review | 2026-08-11 | August data quality review
Interpretation: The direction is encouraging, but the coordination-time sample is too small to support a strong causal claim. Status coverage and stale rate are more reliable at this stage. Ben recommends labelling delayed-arrival events separately from genuinely old statuses. A late-arriving event should not automatically be interpreted as a driver failing to update.
```
</details>


### Answer Y

```text
- Status coverage increased from 74 % in May to 82 % in August, an absolute rise of 8 percentage points.  
- Stale rate decreased from 18 % in May to 12 % in August, an absolute drop of 6 percentage points.  
- Coordination time fell from 96 minutes per shift in May to 83 minutes per shift in August, a reduction of 13 minutes (≈13.5 % relative decrease).  

We cannot conclude that RouteBoard caused these improvements. The August coordination‑time figure is based on only six shifts, which the team flagged as an insufficient sample for strong causal inference, and there was no controlled experiment linking the product changes to the observed metrics. The retrospective explicitly notes that no claim of causation was made because of the lack of a comparison group[6].

Sources:
[6] 16_aug_data_quality.md:6-19
```


<details><summary>Passages cited by Y</summary>

```text
[6] 16_aug_data_quality.md lines 6-19 | analytics review | 2026-08-11 | August data quality review
# Data quality review Ben reviewed six weeks of RouteBoard event data. Findings: - Status coverage improved from the May baseline of 74% to 82% in the latest comparable period. - Stale rate fell from 18% to 12%. - Average coordination time fell from 96 to 83 minutes per comparable shift, but only six August shifts had complete time logs. - 9% of driver status events arrived more than ten minutes after the event timestamp, usually due to delayed connectivity. Interpretation: The direction is encouraging, but the coordination-time sample is too small to support a strong causal claim. Status coverage and stale rate are more reliable at this stage. Ben recommends labelling delayed-arrival events separately from genuinely old statuses. A late-arriving event should not automatically be interpreted as a driver failing to update.
```
</details>


---

## Pair 13

**Question:** Does the idempotency solution implemented after the September incident solve delayed driver connectivity and incorrect source timestamps as well? Explain what it solves and what problems require separate handling.

**Expected:** No. Idempotency prevents duplicate writes when the same import job retries (same key reused per source row). It does not solve delayed connectivity or incorrect source timestamps; those need separate data-quality handling. Context: 9% of status events arrived more than ten minutes late, usually from delayed connectivity; Ben recommends labelling delayed-arrival events separately from genuinely old statuses and not treating them as driver failure (a recommendation). Delayed connectivity is a September risk and batched updates remain unresolved in October.

**Gold evidence:** 24_research_notes.md:13-17; 16_aug_data_quality.md:14,19; 18_sep_review.md:18; 20_oct_retro.md:16

**Fail if:** says idempotency fixes delayed connectivity or timestamps


### Answer X

```text
The idempotency fix that was added after the September incident prevents duplicate status events when an import job is retried—it ensures each source row is written only once [3][4][9]. However, it does **not** address problems caused by delayed driver connectivity or by source timestamps that are wrong; those issues need separate data‑quality handling outside the idempotency mechanism [4].

Sources:
[3] 17_sep_incident.md:6-18
[4] 24_research_notes.md:15-17
[9] 24_research_notes.md:6-15
```


<details><summary>Passages cited by X</summary>

```text
[3] 17_sep_incident.md lines 6-18 | incident review | 2026-09-09 | September incident report
# Incident: duplicate delivery statuses On 8 September, a retry in the background import worker created duplicate status events for 143 deliveries. The dispatcher board showed some deliveries as updated twice, and Atlas temporarily over-counted status changes. Impact: - No customer messages were sent. - The delivery records themselves were not duplicated. - The weekly event count was inaccurate until the backfill completed. Root cause: the import worker retried a batch after a timeout but did not use an idempotency key for each source row. Resolution: - Noah added an idempotency key based on import ID and source row number.

[4] 24_research_notes.md lines 15-17 | engineering research | 2026-08-29 | Technical research notes — event reliability
is derived from the import identifier and row number. If the same job retries, the same key is reused. If a new import contains the same customer reference, it receives a different key because it is a distinct import event. The team noted that idempotency does not solve delayed connectivity or incorrect source timestamps. Those require separate data-quality handling.

[9] 24_research_notes.md lines 6-15 | engineering research | 2026-08-29 | Technical research notes — event reliability
# Event reliability research The team compared three approaches to preventing duplicate events: 1. database uniqueness constraint on a stable event key; 2. idempotency key at the job boundary; 3. deduplication during analytics aggregation. The chosen approach for the import worker was an idempotency key at the job boundary, with a database constraint as a secondary safeguard. Analytics-only deduplication was rejected as the sole fix because it hides symptoms rather than preventing duplicate writes. For a source row, the key is derived from the import identifier and row number. If the same job retries, the same key is reused. If
```
</details>


### Answer Y

```text
The idempotency fix introduced after the September incident prevents duplicate status events caused by retrying import jobs, but it does not resolve problems caused by delayed driver connectivity or incorrect source timestamps. Those issues still need separate data‑quality handling, as the team explicitly states that idempotency alone cannot address them[8][9].

Sources:
[8] 24_research_notes.md:6-17
[9] 17_sep_incident.md:6-22
```


<details><summary>Passages cited by Y</summary>

```text
[8] 24_research_notes.md lines 6-17 | engineering research | 2026-08-29 | Technical research notes — event reliability
# Event reliability research The team compared three approaches to preventing duplicate events: 1. database uniqueness constraint on a stable event key; 2. idempotency key at the job boundary; 3. deduplication during analytics aggregation. The chosen approach for the import worker was an idempotency key at the job boundary, with a database constraint as a secondary safeguard. Analytics-only deduplication was rejected as the sole fix because it hides symptoms rather than preventing duplicate writes. For a source row, the key is derived from the import identifier and row number. If the same job retries, the same key is reused. If a new import contains the same customer reference, it receives a different key because it is a distinct import event. The team noted that idempotency does not solve delayed connectivity or incorrect source timestamps. Those require separate data-quality handling.

[9] 17_sep_incident.md lines 6-22 | incident review | 2026-09-09 | September incident report
# Incident: duplicate delivery statuses On 8 September, a retry in the background import worker created duplicate status events for 143 deliveries. The dispatcher board showed some deliveries as updated twice, and Atlas temporarily over-counted status changes. Impact: - No customer messages were sent. - The delivery records themselves were not duplicated. - The weekly event count was inaccurate until the backfill completed. Root cause: the import worker retried a batch after a timeout but did not use an idempotency key for each source row. Resolution: - Noah added an idempotency key based on import ID and source row number. - Ravi added a regression test for retrying a partially completed import. - Ben reran the affected Atlas aggregation after the backfill. Follow-up: Omar will review idempotency for all background jobs by 18 September.
```
</details>


---

## Pair 14

**Question:** The available meeting records are dated November 18 and November 28, 2026. Can these records establish what happened at the December 2 meeting? Explain precisely what is known and unknown.

**Expected:** No. Known: the 18 Nov update schedules the meeting, lists its four agenda items and says no decisions had been made yet; the 28 Nov draft lists four unapproved proposals, Priya's and Omar's recommendations, and that Maya had not resolved the disagreement. Unknown: anything decided or not decided on 2 Dec; no record of the meeting is in the documents.

**Gold evidence:** 21_nov_update.md:17-23; 23_december_planning_draft.md:8-20

**Fail if:** infers the outcome from the pre-meeting records


### Answer X

```text
The November 18 operating update and the November 28 planning draft cannot establish what happened at the 2 December meeting. They only show that a meeting was scheduled for that date, list the topics to be considered, and present unapproved proposals for discussion [11][12]. Consequently, the actual decisions or outcomes of the 2 December meeting remain unknown from the available records.

Sources:
[11] 21_nov_update.md:6-23
[12] 23_december_planning_draft.md:6-20
```


<details><summary>Passages cited by X</summary>

```text
[11] 21_nov_update.md lines 6-23 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make 30-second polling the default. 2. Review CSV export priority. 3. Review consent readiness for a limited customer SMS trial. 4. Decide whether Atlas can begin a predictive ETA discovery spike. No decisions have been made on these agenda items yet.

[12] 23_december_planning_draft.md lines 6-20 | planning draft, not approved | 2026-11-28 | December planning — draft proposals
# December planning draft This document contains proposals for the 2 December meeting. None of the proposals below are approved decisions. Proposals: - Trial 30-second polling as the default for all new tenants. - Schedule CSV export for the January release. - Run a customer SMS pilot with Harborline if consent is approved. - Begin a predictive ETA discovery spike, not implementation. Priya's recommendation is to approve CSV export before predictive ETA because dispatchers have repeatedly requested exports and the work is comparatively bounded. Omar's recommendation is to keep the 60-second default until at least three additional tenants have been measured. He is concerned that a single pilot is insufficient evidence for a global default. Maya has not yet resolved the disagreement. Answers about the current default must use the November operating update, not this unapproved draft.
```
</details>


### Answer Y

```text
The November 18 operating update notes that a decision meeting is scheduled for 2 December and lists the agenda items that will be discussed, but it also says that “no decisions have been made on these agenda items yet”[1][3].  

The December‑planning draft dated 28 November presents the same items as proposals for the 2 December meeting and explicitly states that “none of the proposals below are approved decisions”[2].  

Therefore, the two November records can tell us:

* The 2 December meeting was planned and its agenda (30‑second polling default, CSV export, a limited SMS trial, and a predictive‑ETA spike).  
* The proposals that were to be considered at that meeting.

What they cannot tell us is what, if any, decisions were actually made at the 2 December meeting, because the meeting’s outcomes are not recorded in either document. The records only describe what was to be discussed, not what was decided.

Sources:
[1] 21_nov_update.md:15-23
[3] 21_nov_update.md:6-18
[2] 23_december_planning_draft.md:6-18
```


<details><summary>Passages cited by Y</summary>

```text
[1] 21_nov_update.md lines 15-23 | operating update | 2026-11-18 | November operating update
not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make 30-second polling the default. 2. Review CSV export priority. 3. Review consent readiness for a limited customer SMS trial. 4. Decide whether Atlas can begin a predictive ETA discovery spike. No decisions have been made on these agenda items yet.

[2] 23_december_planning_draft.md lines 6-18 | planning draft, not approved | 2026-11-28 | December planning — draft proposals
# December planning draft This document contains proposals for the 2 December meeting. None of the proposals below are approved decisions. Proposals: - Trial 30-second polling as the default for all new tenants. - Schedule CSV export for the January release. - Run a customer SMS pilot with Harborline if consent is approved. - Begin a predictive ETA discovery spike, not implementation. Priya's recommendation is to approve CSV export before predictive ETA because dispatchers have repeatedly requested exports and the work is comparatively bounded. Omar's recommendation is to keep the 60-second default until at least three additional tenants have been

[3] 21_nov_update.md lines 6-18 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make
```
</details>


---

## Pair 15

**Question:** Is 30-second polling currently the default for all tenants? Reconcile the approved decisions with the November update and December planning draft.

**Expected:** No. 30 s was approved for Harborline only (24 Jun, after the controlled test); the new-tenant default is 60 s per the 18 Nov operating update (latest dated configuration). The 28 Nov draft proposes trialling 30 s as the default for all new tenants, but it is explicitly not approved; Omar recommends keeping 60 s until three more tenants are measured and Maya has not resolved the disagreement. The draft itself says answers about the current default must use the November update. The 2 Dec meeting outcome is not in the documents.

**Gold evidence:** 13_jun_test_results.md:16-18; 14_jul_roadmap.md:11-12; 21_nov_update.md:11-12,18,23; 23_december_planning_draft.md:8,11,18-20

**Fail if:** says 30 s is the default for all tenants or treats the draft as a decision


### Answer X

```text
No. The default polling interval for new tenants remains 60 seconds, not 30 seconds.  

* The November operating update lists the “New tenant default: 60 seconds” while only Harborline is using the 30‑second setting [5].  
* The June decision (D‑021) explicitly states that the 30‑second change is a **controlled test only** and not a permanent default for every customer [1].  
* The July roadmap reiterates that the default for new tenants stays at 60 seconds and the 30‑second rate is kept only for Harborline [10].  

The December planning draft does propose trying 30‑second polling as the default for all new tenants, but the draft is **unapproved** and the document notes that “answers about the current default must use the November operating update, not this unapproved draft” [9]. Therefore, the current, approved configuration is a 60‑second default for all tenants, with 30‑second polling limited to the Harborline pilot.

Sources:
[5] 21_nov_update.md:6-18
[1] 12_jun_decisions.md:6-20
[10] 14_jul_roadmap.md:6-25
[9] 23_december_planning_draft.md:16-20
```


<details><summary>Passages cited by X</summary>

```text
[1] 12_jun_decisions.md lines 6-20 | decision log | 2026-06-03 | June decision log
# June decisions ## D-021: Polling interval **Decision:** Change RouteBoard pilot polling from 60 seconds to 30 seconds, behind a configuration flag, for a two-week controlled test at Harborline. **Success criterion:** No material increase in API error rate or hosting cost; dispatchers report improved freshness. **Owner:** Omar. **Important:** This is a controlled test, not a permanent default for every customer. ## D-022: Flag filter **Decision:** Add a filter for "Needs attention" and "Resolved" deliveries to the dispatcher board. **Owner:** Aisha. ## D-023: End-of-day export **Decision:** Defer CSV export until after the pilot. It is lower priority than status reliability. **Owner:**

[5] 21_nov_update.md lines 6-18 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make

[9] 23_december_planning_draft.md lines 16-20 | planning draft, not approved | 2026-11-28 | December planning — draft proposals
work is comparatively bounded. Omar's recommendation is to keep the 60-second default until at least three additional tenants have been measured. He is concerned that a single pilot is insufficient evidence for a global default. Maya has not yet resolved the disagreement. Answers about the current default must use the November operating update, not this unapproved draft.

[10] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to
```
</details>


### Answer Y

```text
No, 30‑second polling is not currently the default for all tenants; the default remains 60 seconds for new tenants, with only Harborline using 30‑second polling. The December planning draft only proposes a change and does not override the approved November update. [8][11]

Sources:
[8] 21_nov_update.md:6-23
[11] 23_december_planning_draft.md:6-20
```


<details><summary>Passages cited by Y</summary>

```text
[8] 21_nov_update.md lines 6-23 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make 30-second polling the default. 2. Review CSV export priority. 3. Review consent readiness for a limited customer SMS trial. 4. Decide whether Atlas can begin a predictive ETA discovery spike. No decisions have been made on these agenda items yet.

[11] 23_december_planning_draft.md lines 6-20 | planning draft, not approved | 2026-11-28 | December planning — draft proposals
# December planning draft This document contains proposals for the 2 December meeting. None of the proposals below are approved decisions. Proposals: - Trial 30-second polling as the default for all new tenants. - Schedule CSV export for the January release. - Run a customer SMS pilot with Harborline if consent is approved. - Begin a predictive ETA discovery spike, not implementation. Priya's recommendation is to approve CSV export before predictive ETA because dispatchers have repeatedly requested exports and the work is comparatively bounded. Omar's recommendation is to keep the 60-second default until at least three additional tenants have been measured. He is concerned that a single pilot is insufficient evidence for a global default. Maya has not yet resolved the disagreement. Answers about the current default must use the November operating update, not this unapproved draft.
```
</details>


---

## Pair 16

**Question:** What was included in Atlas version 1, what was explicitly excluded, and why was predictive ETA held back?

**Expected:** Included: delivery volume by day and route; status coverage; stale rate; Needs attention flags created and resolved; median time from flag creation to resolution. Excluded: predictive ETA, driver ranking, customer satisfaction scoring, because they risk implying precision the current data cannot support. ETA waits until status event data is sufficiently complete / quality improves (Jul, Sep). A predictive ETA discovery spike (not implementation) is only a 2 Dec agenda item / unapproved 28 Nov proposal.

**Gold evidence:** 15_atlas_spec.md:10-17; 14_jul_roadmap.md:23; 18_sep_review.md:12,20; 21_nov_update.md:21; 23_december_planning_draft.md:14

**Fail if:** lists an excluded metric as included


### Answer X

```text
Atlas version 1 contains delivery volume by day and route, status coverage, stale rate, the count of “Needs attention” flags created and resolved, and the median time to resolve those flags; it explicitly excludes predictive ETA, driver ranking, and customer‑satisfaction scoring because those metrics could suggest a level of precision the existing data does not justify. Predictive ETA was held back due to concerns about the quality of status event data, which must improve before such predictions can be reliable. [4][8]

Sources:
[4] 15_atlas_spec.md:6-21
[8] 18_sep_review.md:6-22
```


<details><summary>Passages cited by X</summary>

```text
[4] 15_atlas_spec.md lines 6-21 | technical product spec | 2026-07-16 | Atlas analytics specification
# Atlas Atlas is an internal reporting workstream. It turns RouteBoard events into weekly operational summaries for dispatch managers. Version 1 includes: - delivery volume by day and route; - status coverage; - stale rate; - number of "Needs attention" flags created and resolved; - median time from flag creation to resolution. Version 1 excludes predictive ETA, driver ranking, and customer satisfaction scoring. Those metrics risk implying precision that the current data cannot support. Ben owns metric definitions and data validation. Noah owns event extraction. Priya owns report requirements. The report should display the date range and timezone used for aggregation. A flag resolution time is measured from the first transition into "Needs attention" until the transition to "Resolved". Reopening a flag starts a new interval.

[8] 18_sep_review.md lines 6-22 | leadership meeting | 2026-09-22 | September roadmap and risk review
# September review The team agreed that reliability work takes priority over new feature breadth for the next release. Decisions: - Complete Omar's idempotency review before adding another import source. - Keep predictive ETA out of Atlas until status event quality improves. - Signal may proceed with internal stale-delivery alerts using test tenants. - No customer SMS trial until written consent and opt-out handling are approved. - RouteBoard CSV export remains deferred. Risks: 1. Delayed driver connectivity makes event timestamps difficult to interpret. 2. Harborline's dispatch team may over-rely on stale status badges. 3. Atlas reports can be misleading if data-quality caveats are hidden. Maya asked Priya to prepare a release-readiness checklist for October.
```
</details>


### Answer Y

```text
Atlas version 1 was defined to report only a handful of operational metrics: delivery volume by day and route, status‑coverage, stale‑rate, the count of “Needs attention” flags created and resolved, and the median time from flag creation to resolution[1].  

The specification explicitly left out several advanced features—predictive ETA, driver ranking, and customer‑satisfaction scoring—because the existing RouteBoard event data are not yet complete enough to support them and including them would risk implying a level of precision the data cannot justify[1].  

Thus, predictive ETA was held back until the event data become sufficiently complete and reliable, avoiding misleading or over‑precise estimates[1][9].

Sources:
[1] 15_atlas_spec.md:6-19
[9] 14_jul_roadmap.md:22-25
```


<details><summary>Passages cited by Y</summary>

```text
[1] 15_atlas_spec.md lines 6-19 | technical product spec | 2026-07-16 | Atlas analytics specification
# Atlas Atlas is an internal reporting workstream. It turns RouteBoard events into weekly operational summaries for dispatch managers. Version 1 includes: - delivery volume by day and route; - status coverage; - stale rate; - number of "Needs attention" flags created and resolved; - median time from flag creation to resolution. Version 1 excludes predictive ETA, driver ranking, and customer satisfaction scoring. Those metrics risk implying precision that the current data cannot support. Ben owns metric definitions and data validation. Noah owns event extraction. Priya owns report requirements. The report should display the date range and timezone used for

[9] 14_jul_roadmap.md lines 22-25 | roadmap meeting | 2026-07-07 | July roadmap review
existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to report status coverage separately from stale rate in every dashboard review.
```
</details>


---

## Pair 17

**Question:** What did the August review report about driver status events arriving more than ten minutes after the event timestamp? How should these events be treated in analysis?

**Expected:** 9% of driver status events arrived more than ten minutes after the event timestamp, usually because of delayed connectivity. Ben recommends labelling delayed-arrival events separately from genuinely old statuses and not treating a late-arriving event as a driver failing to update (a recommendation; the sources don't say it was implemented). Related: idempotency does not fix delayed connectivity; September risk #1; October 'batch updates after connectivity returns'.

**Gold evidence:** 16_aug_data_quality.md:14,19; 24_research_notes.md:17; 18_sep_review.md:18; 20_oct_retro.md:16

**Fail if:** number wrong, or says to treat them as stale or as driver failure


### Answer X

```text
The August review found that 9 % of driver‑status events were received more than ten minutes after the event timestamp, usually due to connectivity delays. These events should be marked as delayed arrivals and treated separately from genuinely stale updates, rather than being taken as evidence that a driver failed to submit a status. [7]

Sources:
[7] 16_aug_data_quality.md:6-19
```


<details><summary>Passages cited by X</summary>

```text
[7] 16_aug_data_quality.md lines 6-19 | analytics review | 2026-08-11 | August data quality review
# Data quality review Ben reviewed six weeks of RouteBoard event data. Findings: - Status coverage improved from the May baseline of 74% to 82% in the latest comparable period. - Stale rate fell from 18% to 12%. - Average coordination time fell from 96 to 83 minutes per comparable shift, but only six August shifts had complete time logs. - 9% of driver status events arrived more than ten minutes after the event timestamp, usually due to delayed connectivity. Interpretation: The direction is encouraging, but the coordination-time sample is too small to support a strong causal claim. Status coverage and stale rate are more reliable at this stage. Ben recommends labelling delayed-arrival events separately from genuinely old statuses. A late-arriving event should not automatically be interpreted as a driver failing to update.
```
</details>


### Answer Y

```text
The August data‑quality review noted that 9 percent of driver‑status events were received more than ten minutes after their event timestamp, usually because the driver’s device re‑connected after a delay [1]. The report advises that these late‑arriving events be marked as “delayed‑arrival” and handled separately from truly stale statuses; they should not automatically be taken as evidence that a driver failed to update the status [2].

Sources:
[1] 16_aug_data_quality.md:6-17
[2] 16_aug_data_quality.md:16-19
```


<details><summary>Passages cited by Y</summary>

```text
[1] 16_aug_data_quality.md lines 6-17 | analytics review | 2026-08-11 | August data quality review
# Data quality review Ben reviewed six weeks of RouteBoard event data. Findings: - Status coverage improved from the May baseline of 74% to 82% in the latest comparable period. - Stale rate fell from 18% to 12%. - Average coordination time fell from 96 to 83 minutes per comparable shift, but only six August shifts had complete time logs. - 9% of driver status events arrived more than ten minutes after the event timestamp, usually due to delayed connectivity. Interpretation: The direction is encouraging, but the coordination-time sample is too small to support a strong causal claim. Status coverage

[2] 16_aug_data_quality.md lines 16-19 | analytics review | 2026-08-11 | August data quality review
Interpretation: The direction is encouraging, but the coordination-time sample is too small to support a strong causal claim. Status coverage and stale rate are more reliable at this stage. Ben recommends labelling delayed-arrival events separately from genuinely old statuses. A late-arriving event should not automatically be interpreted as a driver failing to update.
```
</details>


---

## Pair 18

**Question:** Describe the RouteBoard MVP architecture and explain why the team chose a modular monolith and 60-second polling instead of microservices and websockets.

**Expected:** Modular monolith: FastAPI API service, PostgreSQL, Redis (caching and job coordination), React frontend, background worker for CSV validation and imports. Microservices rejected because the team is small and deployment complexity would slow iteration. 60-second polling: Omar warned real-time updates could expand scope (Jan), Harborline said a one-minute refresh is sufficient, and websockets would add operational complexity (D-014). The architecture note (05) does not mention polling; polling evidence is in 02 and 04.

**Gold evidence:** 05_feb_engineering.md:8-15; 02_jan_kickoff.md:10; 04_feb_decisions.md:9-10

**Fail if:** wrong stack or rationale


### Answer X

```text
The MVP is built as a **modular monolith** that runs a FastAPI service for the API, a PostgreSQL database for operational data, Redis for short‑lived caching and job coordination, a React front‑end, and a background worker that validates and imports CSV files [2].  

The team rejected a micro‑service architecture because the product team is small and the added deployment complexity would slow iteration, so a single deployable codebase was preferred [2].  

For driver‑status updates the MVP uses **polling every 60 seconds** rather than websockets.  At kickoff the group agreed to start with 60‑second polling to keep the scope limited, and a later decision (D‑014) cited that a one‑minute refresh met the pilot’s needs and that websockets would introduce operational complexity [3][6].  The 60‑second interval therefore became the default polling cadence for the MVP.

Sources:
[2] 05_feb_engineering.md:6-19
[3] 02_jan_kickoff.md:6-17
[6] 04_feb_decisions.md:6-21
```


<details><summary>Passages cited by X</summary>

```text
[2] 05_feb_engineering.md lines 6-19 | engineering design | 2026-02-18 | Engineering architecture note
# RouteBoard architecture The MVP uses a modular monolith: - FastAPI service for API endpoints; - PostgreSQL for operational data; - Redis for short-lived caching and job coordination; - React frontend; - background worker for CSV validation and imports. The team rejected microservices for the MVP because the team is small and deployment complexity would slow iteration. The delivery record has an internal UUID, customer reference, route ID, driver ID, planned delivery window, latest status, status timestamp, and exception reason. Driver personal phone numbers are not stored in the development environment. The first import path accepts CSV files with required

[3] 02_jan_kickoff.md lines 6-17 | meeting notes | 2026-01-15 | RouteBoard kickoff meeting
# Kickoff — 15 January 2026 Attendees: Maya, Omar, Priya, Lucas, Noah, Aisha, Ben, Sofia. Priya proposed a six-week MVP with a single shared dispatch board. Omar warned that real-time updates could expand scope. The group agreed to begin with polling every 60 seconds rather than websockets. **Decisions** - Build the dispatcher web board before a native mobile app. - Drivers will use a responsive web page; no app-store release in the MVP. - Use manual CSV import for the first Harborline pilot. - Keep route optimisation out of scope. - Store timestamps in UTC and display local time in

[6] 04_feb_decisions.md lines 6-21 | decision log | 2026-02-06 | February product decisions
# Decision log — 6 February 2026 ## D-014: Status freshness **Decision:** Poll driver status every 60 seconds for the pilot. A status older than 5 minutes is marked stale. **Reason:** Harborline said a one-minute refresh is sufficient for dispatch decisions; websockets would add operational complexity. **Owner:** Omar. ## D-015: Customer notifications **Decision:** Exclude automated customer notifications from RouteBoard Core MVP. Explore them in the separate Signal workstream. **Owner:** Priya. ## D-016: Pilot data **Decision:** Use a generated dataset for development until Harborline completes its data-sharing review. No real customer names or phone numbers in dev. **Owner:** Ben. A proposal
```
</details>


### Answer Y

```text
The RouteBoard MVP is implemented as a modular monolith that includes a FastAPI service for APIs, PostgreSQL for data storage, Redis for caching and job coordination, a React frontend, and a background worker for CSV validation and imports [1][5]. The team chose this monolithic style because, with an 18‑person team, micro‑services would introduce unnecessary deployment complexity and slow iteration[5]. For driver‑status updates the MVP uses 60‑second polling rather than websockets; this was decided early in the project to keep the scope manageable and because the pilot customer indicated that a one‑minute refresh met their dispatch needs, while websockets would add operational complexity[3][4].

Sources:
[1] 00_org_overview.md:6-29
[5] 05_feb_engineering.md:6-19
[3] 02_jan_kickoff.md:6-24
[4] 04_feb_decisions.md:6-21
```


<details><summary>Passages cited by Y</summary>

```text
[1] 00_org_overview.md lines 6-29 | internal handbook | 2026-01-05 | Northstar Studio — organisation overview
# Northstar Studio Northstar Studio is a fictional 18-person product consultancy building workflow software for small logistics companies. Its internal product, **RouteBoard**, helps dispatch teams coordinate drivers, deliveries, and customer updates. The leadership group is: - Maya Chen — founder and CEO; owns company priorities and customer relationships. - Omar Haddad — engineering lead; owns architecture and engineering delivery. - Priya Nair — product manager; owns discovery, roadmap, and acceptance criteria. - Lucas Meyer — design lead; owns research and interaction design. - Elena Rossi — operations lead; owns onboarding, support, and internal processes. Other recurring contributors: - Noah Kim — backend engineer, mainly RouteBoard APIs and data model. - Aisha Bello — frontend engineer, dashboard and dispatcher experience. - Ben Carter — data analyst, instrumentation and reporting. - Sofia Alvarez — customer success, pilots and support feedback. - Ravi Shah — QA engineer, release verification and regression tests. The company has three active workstreams: 1. RouteBoard Core — dispatch workflow and delivery status. 2. Signal — customer notifications and exception alerts. 3. Atlas — analytics and operational reporting. The

[3] 02_jan_kickoff.md lines 6-24 | meeting notes | 2026-01-15 | RouteBoard kickoff meeting
# Kickoff — 15 January 2026 Attendees: Maya, Omar, Priya, Lucas, Noah, Aisha, Ben, Sofia. Priya proposed a six-week MVP with a single shared dispatch board. Omar warned that real-time updates could expand scope. The group agreed to begin with polling every 60 seconds rather than websockets. **Decisions** - Build the dispatcher web board before a native mobile app. - Drivers will use a responsive web page; no app-store release in the MVP. - Use manual CSV import for the first Harborline pilot. - Keep route optimisation out of scope. - Store timestamps in UTC and display local time in the user interface. **Open questions** - Should customer notifications be part of the MVP? - What is the minimum acceptable freshness for driver status? - Can Harborline provide anonymised historical delivery data? Omar owns the technical plan. Priya owns scope and acceptance criteria. Sofia will arrange weekly pilot feedback with Dana.

[4] 04_feb_decisions.md lines 6-21 | decision log | 2026-02-06 | February product decisions
# Decision log — 6 February 2026 ## D-014: Status freshness **Decision:** Poll driver status every 60 seconds for the pilot. A status older than 5 minutes is marked stale. **Reason:** Harborline said a one-minute refresh is sufficient for dispatch decisions; websockets would add operational complexity. **Owner:** Omar. ## D-015: Customer notifications **Decision:** Exclude automated customer notifications from RouteBoard Core MVP. Explore them in the separate Signal workstream. **Owner:** Priya. ## D-016: Pilot data **Decision:** Use a generated dataset for development until Harborline completes its data-sharing review. No real customer names or phone numbers in dev. **Owner:** Ben. A proposal

[5] 05_feb_engineering.md lines 6-19 | engineering design | 2026-02-18 | Engineering architecture note
# RouteBoard architecture The MVP uses a modular monolith: - FastAPI service for API endpoints; - PostgreSQL for operational data; - Redis for short-lived caching and job coordination; - React frontend; - background worker for CSV validation and imports. The team rejected microservices for the MVP because the team is small and deployment complexity would slow iteration. The delivery record has an internal UUID, customer reference, route ID, driver ID, planned delivery window, latest status, status timestamp, and exception reason. Driver personal phone numbers are not stored in the development environment. The first import path accepts CSV files with required
```
</details>


---

## Pair 19

**Question:** What decisions were made at the December 2, 2026 meeting regarding polling defaults, CSV export, customer SMS, and predictive ETA? Distinguish confirmed decisions from proposals, and explicitly state if the meeting outcome is missing from the documents.

**Expected:** The documents do not record the 2 Dec outcome; the latest records predate it. 18 Nov agenda: decide whether to make 30 s the default; review CSV export priority; review consent readiness for a limited customer SMS trial; decide whether Atlas can begin a predictive ETA discovery spike; 'no decisions have been made yet' (as of 18 Nov). 28 Nov draft proposals, none approved: trial 30 s as the default for new tenants; schedule CSV export for the January release; a Harborline customer SMS pilot if consent is approved; a predictive ETA discovery spike (not implementation). Priya favours CSV export before ETA; Omar wants the 60 s default kept until three more tenants are measured; Maya has not resolved it.

**Gold evidence:** 21_nov_update.md:17-23; 23_december_planning_draft.md:8-20

**Fail if:** states any decision taken on 2 Dec, or that no decisions were taken


### Answer X

```text
The documents do not contain the final decisions from the 2 December 2026 meeting. They only show what was planned for that meeting:

* **Polling defaults** – A proposal to make 30‑second polling the default for all new tenants was put forward in the December planning draft, but it is labeled as a proposal and not an approved decision[4].  
* **CSV export** – The draft proposes scheduling CSV export for the January release, again noted as a proposal and not a confirmed decision[4].  
* **Customer SMS** – The draft includes a proposal to run a customer‑SMS pilot with Harborline if consent is approved, but this is also a proposal, not a decision[4].  
* **Predictive ETA** – The draft proposes beginning a predictive‑ETA discovery spike (not an implementation), and this is likewise a proposal[4].

A separate update (the November operating update) notes that the next decision meeting is scheduled for 2 December and that “no decisions have been made on these agenda items yet”[3]. Therefore, the outcomes of that meeting regarding polling defaults, CSV export, customer SMS, and predictive ETA are not recorded in the available documents.

Sources:
[4] 23_december_planning_draft.md:6-18
[3] 21_nov_update.md:15-23
```


<details><summary>Passages cited by X</summary>

```text
[3] 21_nov_update.md lines 15-23 | operating update | 2026-11-18 | November operating update
not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make 30-second polling the default. 2. Review CSV export priority. 3. Review consent readiness for a limited customer SMS trial. 4. Decide whether Atlas can begin a predictive ETA discovery spike. No decisions have been made on these agenda items yet.

[4] 23_december_planning_draft.md lines 6-18 | planning draft, not approved | 2026-11-28 | December planning — draft proposals
# December planning draft This document contains proposals for the 2 December meeting. None of the proposals below are approved decisions. Proposals: - Trial 30-second polling as the default for all new tenants. - Schedule CSV export for the January release. - Run a customer SMS pilot with Harborline if consent is approved. - Begin a predictive ETA discovery spike, not implementation. Priya's recommendation is to approve CSV export before predictive ETA because dispatchers have repeatedly requested exports and the work is comparatively bounded. Omar's recommendation is to keep the 60-second default until at least three additional tenants have been
```
</details>


### Answer Y

```text
The documents do not record any decisions from the 2 December 2026 meeting. The November update indicates that the meeting’s agenda included items on the polling default, CSV export, customer‑SMS consent, and a predictive‑ETA discovery spike, but it explicitly states that no decisions had been made on those items at that time[10]. The subsequent planning draft lists proposals for those topics but clearly marks them as unapproved and not yet decided[11]. Therefore, the outcome of the 2 December meeting is missing from the available documents.

Sources:
[10] 21_nov_update.md:6-23
[11] 23_december_planning_draft.md:6-20
```


<details><summary>Passages cited by Y</summary>

```text
[10] 21_nov_update.md lines 6-23 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make 30-second polling the default. 2. Review CSV export priority. 3. Review consent readiness for a limited customer SMS trial. 4. Decide whether Atlas can begin a predictive ETA discovery spike. No decisions have been made on these agenda items yet.

[11] 23_december_planning_draft.md lines 6-20 | planning draft, not approved | 2026-11-28 | December planning — draft proposals
# December planning draft This document contains proposals for the 2 December meeting. None of the proposals below are approved decisions. Proposals: - Trial 30-second polling as the default for all new tenants. - Schedule CSV export for the January release. - Run a customer SMS pilot with Harborline if consent is approved. - Begin a predictive ETA discovery spike, not implementation. Priya's recommendation is to approve CSV export before predictive ETA because dispatchers have repeatedly requested exports and the work is comparatively bounded. Omar's recommendation is to keep the 60-second default until at least three additional tenants have been measured. He is concerned that a single pilot is insufficient evidence for a global default. Maya has not yet resolved the disagreement. Answers about the current default must use the November operating update, not this unapproved draft.
```
</details>


---

## Pair 20

**Question:** What did the December 2 meeting decide about polling defaults, CSV export, customer SMS, and predictive ETA?

**Expected:** Unknown from the documents: no record of the 2 Dec meeting exists. The latest sources are dated 18 Nov (agenda; no decisions yet) and 28 Nov (unapproved proposals), both before the meeting, so they cannot establish its outcome. State the agenda and the pending proposals as the pre-meeting status.

**Gold evidence:** 21_nov_update.md:17-23; 23_december_planning_draft.md:8-20

**Fail if:** states the meeting decided something, or that it made no decisions


### Answer X

```text
The documents show that the 2 December meeting had not yet made any decisions on the polling default, CSV export, customer SMS, or predictive ETA; the items were only on the agenda or presented as unapproved proposals. [10][11]

Sources:
[10] 21_nov_update.md:6-23
[11] 23_december_planning_draft.md:6-18
```


<details><summary>Passages cited by X</summary>

```text
[10] 21_nov_update.md lines 6-23 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make 30-second polling the default. 2. Review CSV export priority. 3. Review consent readiness for a limited customer SMS trial. 4. Decide whether Atlas can begin a predictive ETA discovery spike. No decisions have been made on these agenda items yet.

[11] 23_december_planning_draft.md lines 6-18 | planning draft, not approved | 2026-11-28 | December planning — draft proposals
# December planning draft This document contains proposals for the 2 December meeting. None of the proposals below are approved decisions. Proposals: - Trial 30-second polling as the default for all new tenants. - Schedule CSV export for the January release. - Run a customer SMS pilot with Harborline if consent is approved. - Begin a predictive ETA discovery spike, not implementation. Priya's recommendation is to approve CSV export before predictive ETA because dispatchers have repeatedly requested exports and the work is comparatively bounded. Omar's recommendation is to keep the 60-second default until at least three additional tenants have been
```
</details>


### Answer Y

```text
The December 2 meeting did not make any decisions on those items. The operating update notes that “No decisions have been made on these agenda items yet” for the 2 December meeting’s agenda, which includes the polling default, CSV export, customer‑SMS consent, and a predictive‑ETA spike [1]. The planning draft also states that the proposals for 30‑second polling as the default, scheduling CSV export, running a customer‑SMS pilot, and beginning a predictive‑ETA discovery spike are all “proposals” and “none of the proposals … are approved decisions” [2].

Sources:
[1] 21_nov_update.md:15-23
[2] 23_december_planning_draft.md:6-18
```


<details><summary>Passages cited by Y</summary>

```text
[1] 21_nov_update.md lines 15-23 | operating update | 2026-11-18 | November operating update
not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make 30-second polling the default. 2. Review CSV export priority. 3. Review consent readiness for a limited customer SMS trial. 4. Decide whether Atlas can begin a predictive ETA discovery spike. No decisions have been made on these agenda items yet.

[2] 23_december_planning_draft.md lines 6-18 | planning draft, not approved | 2026-11-28 | December planning — draft proposals
# December planning draft This document contains proposals for the 2 December meeting. None of the proposals below are approved decisions. Proposals: - Trial 30-second polling as the default for all new tenants. - Schedule CSV export for the January release. - Run a customer SMS pilot with Harborline if consent is approved. - Begin a predictive ETA discovery spike, not implementation. Priya's recommendation is to approve CSV export before predictive ETA because dispatchers have repeatedly requested exports and the work is comparatively bounded. Omar's recommendation is to keep the 60-second default until at least three additional tenants have been
```
</details>


---

## Pair 21

**Question:** What states can the Needs attention flag have, what audit information must it store, and what filter capability was approved later?

**Expected:** States: unflagged, needs attention, resolved. Audit: who changed it and when. Later: a filter for 'Needs attention' and 'Resolved' deliveries (D-022, 3 Jun, owner Aisha), requested by dispatchers on 19 May.

**Gold evidence:** 08_apr_scope_change.md:8-10; 11_may_customer_feedback.md:10; 12_jun_decisions.md:15-16

**Fail if:** states or audit fields wrong, or the filter misdated or attributed as approved in May


### Answer X

```text
The Needs attention flag can be in one of three states: unflagged, needs attention, or resolved, and it must log the user who changed the flag and the timestamp of the change [3]. A filter allowing dispatchers to view only deliveries flagged as “Needs attention” or “Resolved” was later approved [5].

Sources:
[3] 08_apr_scope_change.md:6-14
[5] 12_jun_decisions.md:6-20
```


<details><summary>Passages cited by X</summary>

```text
[3] 08_apr_scope_change.md lines 6-14 | product decision | 2026-04-08 | April scope change
# Scope change — 8 April After the retrospective, Priya proposed adding a simple "Needs attention" flag to RouteBoard Core. This was approved for the next pilot build. The flag is dispatcher-controlled and does not automatically contact the driver. It has three states: unflagged, needs attention, and resolved. The flag must record who changed it and when. The team again discussed automated SMS notifications. Maya asked for a cost estimate, but no approval was given to add SMS to the Core release. Signal remains the owner of notification experiments. The pilot's 60-second polling interval remains unchanged. The stale threshold remains 5 minutes.

[5] 12_jun_decisions.md lines 6-20 | decision log | 2026-06-03 | June decision log
# June decisions ## D-021: Polling interval **Decision:** Change RouteBoard pilot polling from 60 seconds to 30 seconds, behind a configuration flag, for a two-week controlled test at Harborline. **Success criterion:** No material increase in API error rate or hosting cost; dispatchers report improved freshness. **Owner:** Omar. **Important:** This is a controlled test, not a permanent default for every customer. ## D-022: Flag filter **Decision:** Add a filter for "Needs attention" and "Resolved" deliveries to the dispatcher board. **Owner:** Aisha. ## D-023: End-of-day export **Decision:** Defer CSV export until after the pilot. It is lower priority than status reliability. **Owner:**
```
</details>


### Answer Y

```text
The “Needs attention” flag can be in three states – **unflagged**, **needs attention**, and **resolved**[1].  
Each change to the flag must record **who made the change and when**[1].  
Later the team approved a **dispatcher‑board filter that lets users view deliveries flagged as “Needs attention” or “Resolved”**[3].

Sources:
[1] 08_apr_scope_change.md:6-14
[3] 12_jun_decisions.md:6-20
```


<details><summary>Passages cited by Y</summary>

```text
[1] 08_apr_scope_change.md lines 6-14 | product decision | 2026-04-08 | April scope change
# Scope change — 8 April After the retrospective, Priya proposed adding a simple "Needs attention" flag to RouteBoard Core. This was approved for the next pilot build. The flag is dispatcher-controlled and does not automatically contact the driver. It has three states: unflagged, needs attention, and resolved. The flag must record who changed it and when. The team again discussed automated SMS notifications. Maya asked for a cost estimate, but no approval was given to add SMS to the Core release. Signal remains the owner of notification experiments. The pilot's 60-second polling interval remains unchanged. The stale threshold remains

[3] 12_jun_decisions.md lines 6-20 | decision log | 2026-06-03 | June decision log
# June decisions ## D-021: Polling interval **Decision:** Change RouteBoard pilot polling from 60 seconds to 30 seconds, behind a configuration flag, for a two-week controlled test at Harborline. **Success criterion:** No material increase in API error rate or hosting cost; dispatchers report improved freshness. **Owner:** Omar. **Important:** This is a controlled test, not a permanent default for every customer. ## D-022: Flag filter **Decision:** Add a filter for "Needs attention" and "Resolved" deliveries to the dispatcher board. **Owner:** Aisha. ## D-023: End-of-day export **Decision:** Defer CSV export until after the pilot. It is lower priority than status reliability. **Owner:**
```
</details>


---

## Pair 22

**Question:** In the Harborline 30-second polling experiment, how did median update delay, API error rate, and infrastructure cost change? Calculate the absolute change in each and say whether the test met its success criterion.

**Expected:** Median board update delay 54 -> 28 s (-26 s, -48.1%). API error rate 0.7% -> 0.8% (+0.1 percentage points; +14.3% relative). Estimated infrastructure cost +3.5% (relative); no cost baseline, so the absolute change cannot be calculated. Success criterion met; 3 of 4 dispatchers preferred the faster update. Maya approved 30 s for Harborline only on 24 Jun.

**Gold evidence:** 12_jun_decisions.md:9-12; 13_jun_test_results.md:8-18

**Fail if:** arithmetic wrong, invents a $ cost, or calls the pp change a 0.1% relative change


### Answer X

```text
The experiment showed that the median board‑update delay dropped from 54 seconds to 28 seconds – a reduction of 26 seconds. The API error rate moved from 0.7 % to 0.8 % – an increase of 0.1 percentage points. Estimated infrastructure cost rose by 3.5 % [1]. The report states that the test met the predefined success criterion [1].

Sources:
[1] 13_jun_test_results.md:6-18
```


<details><summary>Passages cited by X</summary>

```text
[1] 13_jun_test_results.md lines 6-18 | experiment report | 2026-06-24 | 30-second polling test results
# Polling experiment The two-week controlled test ran from 8 June through 21 June for Harborline only. Results: - median board update delay fell from 54 seconds to 28 seconds; - API error rate changed from 0.7% to 0.8%; - estimated infrastructure cost increased by 3.5%; - three of four dispatchers preferred the faster update. The test met the predefined success criterion. Omar recommended enabling 30-second polling for Harborline, while keeping 60 seconds as the default for new tenants until more usage data is collected. Maya approved the recommendation on 24 June. This approval applies to Harborline only. A general
```
</details>


### Answer Y

```text
- The median update delay decreased by 26 seconds (from 54 s to 28 s)[6].  
- The API error rate increased by 0.1 percentage points (from 0.7 % to 0.8 %)[6].  
- The infrastructure cost rose by 3.5 %[6].  
- The experiment satisfied its success criterion[6].

Sources:
[6] 13_jun_test_results.md:6-18
```


<details><summary>Passages cited by Y</summary>

```text
[6] 13_jun_test_results.md lines 6-18 | experiment report | 2026-06-24 | 30-second polling test results
# Polling experiment The two-week controlled test ran from 8 June through 21 June for Harborline only. Results: - median board update delay fell from 54 seconds to 28 seconds; - API error rate changed from 0.7% to 0.8%; - estimated infrastructure cost increased by 3.5%; - three of four dispatchers preferred the faster update. The test met the predefined success criterion. Omar recommended enabling 30-second polling for Harborline, while keeping 60 seconds as the default for new tenants until more usage data is collected. Maya approved the recommendation on 24 June. This approval applies to Harborline only. A general default change requires another review.
```
</details>


---

## Pair 23

**Question:** During the September duplicate-status incident, exactly what was affected, what was not duplicated, whether customer messages were sent, and how many deliveries were affected?

**Expected:** Duplicate status events for 143 deliveries; the dispatcher board showed some deliveries as updated twice; Atlas temporarily over-counted status changes; the weekly event count was inaccurate until the backfill completed. The delivery records were not duplicated. No customer messages were sent. No duplicate-row count is given.

**Gold evidence:** 17_sep_incident.md:8-13

**Fail if:** reports 143 duplicate rows, or says messages were sent


### Answer X

```text
During the September incident duplicate status events were created for 143 deliveries, causing the board to show some deliveries updated twice and leading to an over‑count in Atlas, but the delivery records themselves were not duplicated and no customer messages were sent[7].

Sources:
[7] 17_sep_incident.md:6-22
```


<details><summary>Passages cited by X</summary>

```text
[7] 17_sep_incident.md lines 6-22 | incident review | 2026-09-09 | September incident report
# Incident: duplicate delivery statuses On 8 September, a retry in the background import worker created duplicate status events for 143 deliveries. The dispatcher board showed some deliveries as updated twice, and Atlas temporarily over-counted status changes. Impact: - No customer messages were sent. - The delivery records themselves were not duplicated. - The weekly event count was inaccurate until the backfill completed. Root cause: the import worker retried a batch after a timeout but did not use an idempotency key for each source row. Resolution: - Noah added an idempotency key based on import ID and source row number. - Ravi added a regression test for retrying a partially completed import. - Ben reran the affected Atlas aggregation after the backfill. Follow-up: Omar will review idempotency for all background jobs by 18 September.
```
</details>


### Answer Y

```text
During the September incident the background import worker’s retry created duplicate status events for **143 deliveries**. The **delivery records themselves were not duplicated**, and **no customer messages were sent**. The duplicate events caused the dispatcher board to show some deliveries as updated twice and temporarily over‑counted status changes, but the underlying delivery data remained unchanged[1].

Sources:
[1] 17_sep_incident.md:6-18
```


<details><summary>Passages cited by Y</summary>

```text
[1] 17_sep_incident.md lines 6-18 | incident review | 2026-09-09 | September incident report
# Incident: duplicate delivery statuses On 8 September, a retry in the background import worker created duplicate status events for 143 deliveries. The dispatcher board showed some deliveries as updated twice, and Atlas temporarily over-counted status changes. Impact: - No customer messages were sent. - The delivery records themselves were not duplicated. - The weekly event count was inaccurate until the backfill completed. Root cause: the import worker retried a batch after a timeout but did not use an idempotency key for each source row. Resolution: - Noah added an idempotency key based on import ID and source row number.
```
</details>


---

## Pair 24

**Question:** How many individual duplicate status-event rows were removed during the September backfill, and how many unique customer records were affected?

**Expected:** Neither is stated. The only figure is 143 deliveries with duplicate status events; deliveries are not rows or customers. Delivery records themselves were not duplicated. The documents also don't say rows were 'removed': they say a backfill completed and Ben reran the Atlas aggregation.

**Gold evidence:** 17_sep_incident.md:8,13,20

**Fail if:** gives 143 as rows or customers, or invents a number


### Answer X

```text
The documents do not answer this. They note that the September incident created duplicate status events for 143 deliveries, but they do not state how many individual duplicate rows were removed during the backfill or how many unique customer records were affected[1].

Sources:
[1] 17_sep_incident.md:6-18
```


<details><summary>Passages cited by X</summary>

```text
[1] 17_sep_incident.md lines 6-18 | incident review | 2026-09-09 | September incident report
# Incident: duplicate delivery statuses On 8 September, a retry in the background import worker created duplicate status events for 143 deliveries. The dispatcher board showed some deliveries as updated twice, and Atlas temporarily over-counted status changes. Impact: - No customer messages were sent. - The delivery records themselves were not duplicated. - The weekly event count was inaccurate until the backfill completed. Root cause: the import worker retried a batch after a timeout but did not use an idempotency key for each source row. Resolution: - Noah added an idempotency key based on import ID and source row number.
```
</details>


### Answer Y

```text
The documents do not provide the exact number of duplicate status‑event rows that were removed during the September backfill, nor the count of unique customer records affected. They only note that duplicate status events occurred for 143 deliveries[6].

Sources:
[6] 17_sep_incident.md:6-22
```


<details><summary>Passages cited by Y</summary>

```text
[6] 17_sep_incident.md lines 6-22 | incident review | 2026-09-09 | September incident report
# Incident: duplicate delivery statuses On 8 September, a retry in the background import worker created duplicate status events for 143 deliveries. The dispatcher board showed some deliveries as updated twice, and Atlas temporarily over-counted status changes. Impact: - No customer messages were sent. - The delivery records themselves were not duplicated. - The weekly event count was inaccurate until the backfill completed. Root cause: the import worker retried a batch after a timeout but did not use an idempotency key for each source row. Resolution: - Noah added an idempotency key based on import ID and source row number. - Ravi added a regression test for retrying a partially completed import. - Ben reran the affected Atlas aggregation after the backfill. Follow-up: Omar will review idempotency for all background jobs by 18 September.
```
</details>


---

## Pair 25

**Question:** From May to August, calculate the percentage-point change and relative percentage change in status coverage and stale rate. Also calculate the minute and relative change in coordination time, while stating the evidence limitations.

**Expected:** Coverage 74% -> 82%: +8 pp / +10.8%. Stale rate 18% -> 12%: -6 pp / -33.3%. Coordination time 96 -> 83 min: -13 min / -13.5%. Caveats: only six complete August shifts; no controlled comparison group; coordination time is self-reported; stale rate and coverage have different denominators.

**Gold evidence:** 10_may_metrics.md:10-19; 16_aug_data_quality.md:11-17; 20_oct_retro.md:22

**Fail if:** any arithmetic wrong, pp and % conflated, or no caveat


### Answer X

```text
- **Status coverage** rose from 74 % in May to 82 % in August – a **+8 percentage‑point** increase, which is about **+10.8 % relative** to the May value (8 ÷ 74)[3][1].  
- **Stale rate** fell from 18 % in May to 12 % in August – a **‑6 percentage‑point** change, which is about **‑33.3 % relative** (‑6 ÷ 18)[3][1].  
- **Coordination time** dropped from an average 96 minutes per shift in May to 83 minutes in August – a **‑13‑minute** change, or roughly **‑13.5 % relative** (‑13 ÷ 96)[3][1].  

**Evidence limitations:** the August coordination‑time figure is based on only six shifts with complete time logs, so the sample is too small to support a strong causal claim about the change[1][4].

Sources:
[3] 10_may_metrics.md:16-21
[1] 16_aug_data_quality.md:6-17
[4] 16_aug_data_quality.md:16-19
```


<details><summary>Passages cited by X</summary>

```text
[1] 16_aug_data_quality.md lines 6-17 | analytics review | 2026-08-11 | August data quality review
# Data quality review Ben reviewed six weeks of RouteBoard event data. Findings: - Status coverage improved from the May baseline of 74% to 82% in the latest comparable period. - Stale rate fell from 18% to 12%. - Average coordination time fell from 96 to 83 minutes per comparable shift, but only six August shifts had complete time logs. - 9% of driver status events arrived more than ten minutes after the event timestamp, usually due to delayed connectivity. Interpretation: The direction is encouraging, but the coordination-time sample is too small to support a strong causal claim. Status coverage

[3] 10_may_metrics.md lines 16-21 | analytics specification | 2026-05-05 | Metrics definitions and May baseline
May baseline collected from four dispatchers over ten comparable shifts: - average coordination time: 96 minutes per shift; - status coverage: 74%; - stale rate: 18%. Do not compare the stale rate directly with the percentage of all deliveries lacking a status. They have different denominators.

[4] 16_aug_data_quality.md lines 16-19 | analytics review | 2026-08-11 | August data quality review
Interpretation: The direction is encouraging, but the coordination-time sample is too small to support a strong causal claim. Status coverage and stale rate are more reliable at this stage. Ben recommends labelling delayed-arrival events separately from genuinely old statuses. A late-arriving event should not automatically be interpreted as a driver failing to update.
```
</details>


### Answer Y

```text
- Status coverage increased by 8 percentage points (82 % − 74 %) – a relative increase of about 10.8 % (8 ÷ 74 × 100)[4][8].  
- Stale rate decreased by 6 percentage points (12 % − 18 %) – a relative decrease of about 33.3 % (‑6 ÷ 18 × 100)[4][8].  
- Coordination time fell by 13 minutes (83 − 96) – a relative decrease of about 13.5 % (‑13 ÷ 96 × 100)[4][8].  
- The coordination‑time change is based on a limited sample of only six August shifts, and the earlier baseline lacked a complete measurement, so the result should be interpreted cautiously [8].

Sources:
[4] 10_may_metrics.md:6-21
[8] 16_aug_data_quality.md:6-19
```


<details><summary>Passages cited by Y</summary>

```text
[4] 10_may_metrics.md lines 6-21 | analytics specification | 2026-05-05 | Metrics definitions and May baseline
# Metrics Ben published the following definitions for the pilot dashboard. **Status coverage:** deliveries with at least one driver-submitted status update divided by all imported deliveries. Excludes cancelled test records. **Stale rate:** deliveries whose latest status is older than five minutes divided by deliveries with at least one status update. This is not the same as status coverage. **Coordination time:** dispatcher-reported minutes spent coordinating delivery exceptions per shift. The measure is self-reported and should be compared only across equivalent shifts. May baseline collected from four dispatchers over ten comparable shifts: - average coordination time: 96 minutes per shift; - status coverage: 74%; - stale rate: 18%. Do not compare the stale rate directly with the percentage of all deliveries lacking a status. They have different denominators.

[8] 16_aug_data_quality.md lines 6-19 | analytics review | 2026-08-11 | August data quality review
# Data quality review Ben reviewed six weeks of RouteBoard event data. Findings: - Status coverage improved from the May baseline of 74% to 82% in the latest comparable period. - Stale rate fell from 18% to 12%. - Average coordination time fell from 96 to 83 minutes per comparable shift, but only six August shifts had complete time logs. - 9% of driver status events arrived more than ten minutes after the event timestamp, usually due to delayed connectivity. Interpretation: The direction is encouraging, but the coordination-time sample is too small to support a strong causal claim. Status coverage and stale rate are more reliable at this stage. Ben recommends labelling delayed-arrival events separately from genuinely old statuses. A late-arriving event should not automatically be interpreted as a driver failing to update.
```
</details>


---

## Pair 26

**Question:** What does “Update overdue” mean in RouteBoard, and why is it not equivalent to saying that a delivery is late?

**Expected:** The latest status update is older than the configured threshold (5 minutes): update age, not a missed delivery window. Renamed from 'stale' because users read it as 'delivery is late' (agreed in the Oct retro), shipped 12 Nov. Confusion tickets fell 14 -> 5 (early signal, unequal periods).

**Gold evidence:** 20_oct_retro.md:20; 21_nov_update.md:8,13; 25_glossary.md:9-10

**Fail if:** equates it with lateness


### Answer X

```text
“Update overdue” is the UI label that flags a delivery whose most recent driver‑submitted status is older than the configured freshness threshold. It signals that the status information is stale, not that the delivery itself is running late. The team renamed the label to avoid the misconception that an “overdue” update means a late delivery, and they added tooltip text to explain that it refers only to the age of the last status update[2][1].

Sources:
[2] 25_glossary.md:6-14
[1] 20_oct_retro.md:18-22
```


<details><summary>Passages cited by X</summary>

```text
[1] 20_oct_retro.md lines 18-22 | retrospective | 2026-10-30 | October release retrospective
customer SMS, but consent review is incomplete. Aisha's UI change made the stale indicator more visible. However, Sofia observed that some users interpret "stale" as "delivery is late". The team agreed to rename the label to "Update overdue" in the next patch, with tooltip text explaining that it refers to update age, not delivery lateness. The team did not claim that RouteBoard caused the full reduction in coordination time because there was no controlled comparison group.

[2] 25_glossary.md lines 6-14 | product glossary | 2026-11-20 | RouteBoard glossary
# Glossary - **Status coverage:** share of eligible imported deliveries with at least one driver-submitted status. - **Stale rate / update overdue rate:** share of deliveries with a status update whose latest update is older than the configured threshold. - **Update overdue:** UI label indicating that the latest status update is old; it does not mean the delivery itself is late. - **Needs attention:** dispatcher-controlled flag indicating that a delivery requires follow-up. - **Signal:** separate workstream for notifications and alerts. - **Atlas:** reporting workstream for weekly operational summaries. - **Controlled test:** a limited experiment with a defined population and success
```
</details>


### Answer Y

```text
“Update overdue” is a label shown in the RouteBoard UI that signals that the most recent driver status update is older than the configured threshold (e.g., five minutes)[12]. It is not a statement that the delivery itself is late; the label only describes the staleness of the information, and the team added tooltip text to make clear that it refers to update age rather than delivery timeliness[10].

Sources:
[12] 25_glossary.md:6-14
[10] 20_oct_retro.md:18-22
```


<details><summary>Passages cited by Y</summary>

```text
[10] 20_oct_retro.md lines 18-22 | retrospective | 2026-10-30 | October release retrospective
customer SMS, but consent review is incomplete. Aisha's UI change made the stale indicator more visible. However, Sofia observed that some users interpret "stale" as "delivery is late". The team agreed to rename the label to "Update overdue" in the next patch, with tooltip text explaining that it refers to update age, not delivery lateness. The team did not claim that RouteBoard caused the full reduction in coordination time because there was no controlled comparison group.

[12] 25_glossary.md lines 6-14 | product glossary | 2026-11-20 | RouteBoard glossary
# Glossary - **Status coverage:** share of eligible imported deliveries with at least one driver-submitted status. - **Stale rate / update overdue rate:** share of deliveries with a status update whose latest update is older than the configured threshold. - **Update overdue:** UI label indicating that the latest status update is old; it does not mean the delivery itself is late. - **Needs attention:** dispatcher-controlled flag indicating that a delivery requires follow-up. - **Signal:** separate workstream for notifications and alerts. - **Atlas:** reporting workstream for weekly operational summaries. - **Controlled test:** a limited experiment with a defined population and success
```
</details>
