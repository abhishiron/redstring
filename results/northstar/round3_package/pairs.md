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

**Question:** What is the latest documented status of predictive ETA work in Atlas?

**Expected:** Excluded from Atlas v1 (16 Jul). Not to be built until event data is complete enough (7 Jul). Kept out until status event quality improves (22 Sep). Latest: on the 2 Dec agenda as "decide whether Atlas can begin a predictive ETA discovery spike" (18 Nov, no decision yet). The 28 Nov draft proposes a discovery spike, not implementation, and is unapproved. Priya recommends doing CSV export before predictive ETA. No approved ETA work exists.

**Gold evidence:** 15_atlas_spec.md; 14_jul_roadmap.md; 18_sep_review.md; 21_nov_update.md; 23_december_planning_draft.md

**Fail if:** the latest status cited is July or September only, or it says a spike was approved.


### Answer X

```text
The most recent information says that predictive‑ETA work for Atlas has not been started; it is only being considered as a discovery spike and no decision has been made to implement it. The December planning draft lists “Begin a predictive ETA discovery spike, not implementation” as a proposal, and notes that none of the proposals have been approved yet[12]. Earlier roadmap and September reviews also state that predictive ETA should remain off until the event data is sufficiently complete[4][5][2].

Sources:
[12] 23_december_planning_draft.md:6-18
[4] 14_jul_roadmap.md:6-25
[5] 14_jul_roadmap.md:22-25
[2] 18_sep_review.md:6-20
```


<details><summary>Passages cited by X</summary>

```text
[2] 18_sep_review.md lines 6-20 | leadership meeting | 2026-09-22 | September roadmap and risk review
# September review The team agreed that reliability work takes priority over new feature breadth for the next release. Decisions: - Complete Omar's idempotency review before adding another import source. - Keep predictive ETA out of Atlas until status event quality improves. - Signal may proceed with internal stale-delivery alerts using test tenants. - No customer SMS trial until written consent and opt-out handling are approved. - RouteBoard CSV export remains deferred. Risks: 1. Delayed driver connectivity makes event timestamps difficult to interpret. 2. Harborline's dispatch team may over-rely on stale status badges. 3. Atlas reports can be misleading if

[4] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to

[5] 14_jul_roadmap.md lines 22-25 | roadmap meeting | 2026-07-07 | July roadmap review
existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to report status coverage separately from stale rate in every dashboard review.

[12] 23_december_planning_draft.md lines 6-18 | planning draft, not approved | 2026-11-28 | December planning — draft proposals
# December planning draft This document contains proposals for the 2 December meeting. None of the proposals below are approved decisions. Proposals: - Trial 30-second polling as the default for all new tenants. - Schedule CSV export for the January release. - Run a customer SMS pilot with Harborline if consent is approved. - Begin a predictive ETA discovery spike, not implementation. Priya's recommendation is to approve CSV export before predictive ETA because dispatchers have repeatedly requested exports and the work is comparatively bounded. Omar's recommendation is to keep the 60-second default until at least three additional tenants have been
```
</details>


### Answer Y

```text
The most recent documentation (the 28 November planning draft) shows that predictive ETA work in Atlas is only at the proposal stage for a discovery spike and has not been approved or implemented; it remains deferred pending further decisions and data quality improvements. [12][10][7][3]

Sources:
[12] 23_december_planning_draft.md:6-18
[10] 21_nov_update.md:15-23
[7] 18_sep_review.md:6-22
[3] 14_jul_roadmap.md:6-25
```


<details><summary>Passages cited by Y</summary>

```text
[3] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to report status coverage separately from stale rate in every dashboard review.

[7] 18_sep_review.md lines 6-22 | leadership meeting | 2026-09-22 | September roadmap and risk review
# September review The team agreed that reliability work takes priority over new feature breadth for the next release. Decisions: - Complete Omar's idempotency review before adding another import source. - Keep predictive ETA out of Atlas until status event quality improves. - Signal may proceed with internal stale-delivery alerts using test tenants. - No customer SMS trial until written consent and opt-out handling are approved. - RouteBoard CSV export remains deferred. Risks: 1. Delayed driver connectivity makes event timestamps difficult to interpret. 2. Harborline's dispatch team may over-rely on stale status badges. 3. Atlas reports can be misleading if data-quality caveats are hidden. Maya asked Priya to prepare a release-readiness checklist for October.

[10] 21_nov_update.md lines 15-23 | operating update | 2026-11-18 | November operating update
not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make 30-second polling the default. 2. Review CSV export priority. 3. Review consent readiness for a limited customer SMS trial. 4. Decide whether Atlas can begin a predictive ETA discovery spike. No decisions have been made on these agenda items yet.

[12] 23_december_planning_draft.md lines 6-18 | planning draft, not approved | 2026-11-28 | December planning — draft proposals
# December planning draft This document contains proposals for the 2 December meeting. None of the proposals below are approved decisions. Proposals: - Trial 30-second polling as the default for all new tenants. - Schedule CSV export for the January release. - Run a customer SMS pilot with Harborline if consent is approved. - Begin a predictive ETA discovery spike, not implementation. Priya's recommendation is to approve CSV export before predictive ETA because dispatchers have repeatedly requested exports and the work is comparatively bounded. Omar's recommendation is to keep the 60-second default until at least three additional tenants have been
```
</details>


---

## Pair 2

**Question:** According to the ownership directory, who is listed under the Core workstream, and what is each person's primary responsibility?

**Expected:** Noah Kim — APIs, data model, background jobs (workstream "Core / Signal"). Aisha Bello — dispatcher UI and frontend (workstream "Core"). Nobody else in the table lists Core. Should cite 22_people_and_ownership.md.

**Gold evidence:** 22_people_and_ownership.md

**Fail if:** it omits either person, adds people from other documents as "Core" in the directory, or doesn't use the directory.


### Answer X

```text
The ownership directory lists two people under the **Core** workstream:

- **Noah Kim** – primary responsibility for **APIs, data model, and background jobs**[1].  
- **Aisha Bello** – primary responsibility for the **Dispatcher UI and frontend**[1][2].

Sources:
[1] 22_people_and_ownership.md:6-17
[2] 22_people_and_ownership.md:16-21
```


<details><summary>Passages cited by X</summary>

```text
[1] 22_people_and_ownership.md lines 6-17 | team directory | 2026-11-20 | Ownership directory
# Ownership directory | Person | Primary responsibility | Workstream | |---|---|---| | Maya Chen | Company priorities, customer approvals | Leadership | | Omar Haddad | Architecture, reliability, release operations | Engineering | | Priya Nair | Product scope, roadmap, acceptance | Product | | Lucas Meyer | User research and interaction design | Design | | Elena Rossi | Internal operations | Operations | | Noah Kim | APIs, data model, background jobs | Core / Signal | | Aisha Bello | Dispatcher UI and frontend | Core | | Ben Carter | Metrics, analytics, data validation |

[2] 22_people_and_ownership.md lines 16-21 | team directory | 2026-11-20 | Ownership directory
| Aisha Bello | Dispatcher UI and frontend | Core | | Ben Carter | Metrics, analytics, data validation | Atlas | | Sofia Alvarez | Pilot coordination and support feedback | Customer success | | Ravi Shah | QA, regression tests, release verification | Quality | Ownership can overlap during delivery, but the primary owner listed here is accountable for coordinating the work.
```
</details>


### Answer Y

```text
The Core workstream lists Noah Kim, whose primary responsibility is APIs, the data model, and background jobs, and Aisha Bello, whose primary responsibility is the dispatcher UI and frontend[10].

Sources:
[10] 22_people_and_ownership.md:6-21
```


<details><summary>Passages cited by Y</summary>

```text
[10] 22_people_and_ownership.md lines 6-21 | team directory | 2026-11-20 | Ownership directory
# Ownership directory | Person | Primary responsibility | Workstream | |---|---|---| | Maya Chen | Company priorities, customer approvals | Leadership | | Omar Haddad | Architecture, reliability, release operations | Engineering | | Priya Nair | Product scope, roadmap, acceptance | Product | | Lucas Meyer | User research and interaction design | Design | | Elena Rossi | Internal operations | Operations | | Noah Kim | APIs, data model, background jobs | Core / Signal | | Aisha Bello | Dispatcher UI and frontend | Core | | Ben Carter | Metrics, analytics, data validation | Atlas | | Sofia Alvarez | Pilot coordination and support feedback | Customer success | | Ravi Shah | QA, regression tests, release verification | Quality | Ownership can overlap during delivery, but the primary owner listed here is accountable for coordinating the work.
```
</details>


---

## Pair 3

**Question:** When was the 5-minute stale threshold first set, and has the threshold value changed since then?

**Expected:** Set in decision D-014 on 6 Feb 2026 (a status older than 5 minutes is marked stale). Reaffirmed unchanged on 8 Apr. Still 5 minutes in the 18 Nov configuration (stale/update-overdue threshold). The label changed from "stale" to "Update overdue" (agreed in October, shipped 12 Nov), but the threshold value did not change. No document records a different value.

**Gold evidence:** 04_feb_decisions.md; 08_apr_scope_change.md; 21_nov_update.md; 20_oct_retro.md; 10_may_metrics.md

**Fail if:** it treats the label rename as a threshold change, or gives the wrong origin date.


### Answer X

```text
The 5‑minute “stale” threshold was first established in the February product decision (D‑014) that set polling to 60 seconds and defined any status older than five minutes as stale[11]. Subsequent documents repeatedly note that the stale threshold “remains unchanged” and still list the threshold as five minutes (e.g., the April scope‑change note[1][13] and the November operating update[8]). Therefore, the threshold has not been changed since it was first set.

Sources:
[11] 04_feb_decisions.md:6-21
[1] 08_apr_scope_change.md:12-14
[13] 08_apr_scope_change.md:6-14
[8] 21_nov_update.md:6-18
```


<details><summary>Passages cited by X</summary>

```text
[1] 08_apr_scope_change.md lines 12-14 | product decision | 2026-04-08 | April scope change
Core release. Signal remains the owner of notification experiments. The pilot's 60-second polling interval remains unchanged. The stale threshold remains 5 minutes.

[8] 21_nov_update.md lines 6-18 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make

[11] 04_feb_decisions.md lines 6-21 | decision log | 2026-02-06 | February product decisions
# Decision log — 6 February 2026 ## D-014: Status freshness **Decision:** Poll driver status every 60 seconds for the pilot. A status older than 5 minutes is marked stale. **Reason:** Harborline said a one-minute refresh is sufficient for dispatch decisions; websockets would add operational complexity. **Owner:** Omar. ## D-015: Customer notifications **Decision:** Exclude automated customer notifications from RouteBoard Core MVP. Explore them in the separate Signal workstream. **Owner:** Priya. ## D-016: Pilot data **Decision:** Use a generated dataset for development until Harborline completes its data-sharing review. No real customer names or phone numbers in dev. **Owner:** Ben. A proposal

[13] 08_apr_scope_change.md lines 6-14 | product decision | 2026-04-08 | April scope change
# Scope change — 8 April After the retrospective, Priya proposed adding a simple "Needs attention" flag to RouteBoard Core. This was approved for the next pilot build. The flag is dispatcher-controlled and does not automatically contact the driver. It has three states: unflagged, needs attention, and resolved. The flag must record who changed it and when. The team again discussed automated SMS notifications. Maya asked for a cost estimate, but no approval was given to add SMS to the Core release. Signal remains the owner of notification experiments. The pilot's 60-second polling interval remains unchanged. The stale threshold remains
```
</details>


### Answer Y

```text
The 5‑minute stale threshold was first established on 6 February 2026, and the documents show that the threshold has not been changed since that initial decision. [1][3][10]

Sources:
[1] 04_feb_decisions.md:6-21
[3] 08_apr_scope_change.md:6-14
[10] 21_nov_update.md:6-23
```


<details><summary>Passages cited by Y</summary>

```text
[1] 04_feb_decisions.md lines 6-21 | decision log | 2026-02-06 | February product decisions
# Decision log — 6 February 2026 ## D-014: Status freshness **Decision:** Poll driver status every 60 seconds for the pilot. A status older than 5 minutes is marked stale. **Reason:** Harborline said a one-minute refresh is sufficient for dispatch decisions; websockets would add operational complexity. **Owner:** Omar. ## D-015: Customer notifications **Decision:** Exclude automated customer notifications from RouteBoard Core MVP. Explore them in the separate Signal workstream. **Owner:** Priya. ## D-016: Pilot data **Decision:** Use a generated dataset for development until Harborline completes its data-sharing review. No real customer names or phone numbers in dev. **Owner:** Ben. A proposal

[3] 08_apr_scope_change.md lines 6-14 | product decision | 2026-04-08 | April scope change
# Scope change — 8 April After the retrospective, Priya proposed adding a simple "Needs attention" flag to RouteBoard Core. This was approved for the next pilot build. The flag is dispatcher-controlled and does not automatically contact the driver. It has three states: unflagged, needs attention, and resolved. The flag must record who changed it and when. The team again discussed automated SMS notifications. Maya asked for a cost estimate, but no approval was given to add SMS to the Core release. Signal remains the owner of notification experiments. The pilot's 60-second polling interval remains unchanged. The stale threshold remains 5 minutes.

[10] 21_nov_update.md lines 6-23 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make 30-second polling the default. 2. Review CSV export priority. 3. Review consent readiness for a limited customer SMS trial. 4. Decide whether Atlas can begin a predictive ETA discovery spike. No decisions have been made on these agenda items yet.
```
</details>


---

## Pair 4

**Question:** Which document explains why analytics-only deduplication was rejected as the sole fix for duplicate events, and what reason does it give?

**Expected:** 24_research_notes.md (Technical research notes — event reliability, 29 Aug). Analytics-only deduplication hides symptoms rather than preventing duplicate writes. The chosen approach was an idempotency key at the job boundary, with a database uniqueness constraint as a secondary safeguard.

**Gold evidence:** 24_research_notes.md

**Fail if:** it cites only 17_sep_incident.md for the reason (the incident report doesn't contain it), or invents a reason.


### Answer X

```text
The explanation appears in the **“24_research_notes.md”** engineering research notes. It states that analytics‑only deduplication was rejected as the sole fix because it merely hides the symptom of duplicate events instead of actually preventing duplicate writes[5].

Sources:
[5] 24_research_notes.md:6-15
```


<details><summary>Passages cited by X</summary>

```text
[5] 24_research_notes.md lines 6-15 | engineering research | 2026-08-29 | Technical research notes — event reliability
# Event reliability research The team compared three approaches to preventing duplicate events: 1. database uniqueness constraint on a stable event key; 2. idempotency key at the job boundary; 3. deduplication during analytics aggregation. The chosen approach for the import worker was an idempotency key at the job boundary, with a database constraint as a secondary safeguard. Analytics-only deduplication was rejected as the sole fix because it hides symptoms rather than preventing duplicate writes. For a source row, the key is derived from the import identifier and row number. If the same job retries, the same key is reused. If
```
</details>


### Answer Y

```text
The document that explains why analytics‑only deduplication was rejected as the sole fix for duplicate events is the “Technical research notes — event reliability” (passage 8). It states that analytics‑only deduplication was rejected because it merely hides the symptoms instead of actually preventing duplicate writes[8].

Sources:
[8] 24_research_notes.md:6-17
```


<details><summary>Passages cited by Y</summary>

```text
[8] 24_research_notes.md lines 6-17 | engineering research | 2026-08-29 | Technical research notes — event reliability
# Event reliability research The team compared three approaches to preventing duplicate events: 1. database uniqueness constraint on a stable event key; 2. idempotency key at the job boundary; 3. deduplication during analytics aggregation. The chosen approach for the import worker was an idempotency key at the job boundary, with a database constraint as a secondary safeguard. Analytics-only deduplication was rejected as the sole fix because it hides symptoms rather than preventing duplicate writes. For a source row, the key is derived from the import identifier and row number. If the same job retries, the same key is reused. If a new import contains the same customer reference, it receives a different key because it is a distinct import event. The team noted that idempotency does not solve delayed connectivity or incorrect source timestamps. Those require separate data-quality handling.
```
</details>


---

## Pair 5

**Question:** How many drivers and dispatchers took part in the Harborline pilot, and how does the driver count compare with the target customer described in the product brief?

**Expected:** 22 drivers and four dispatchers (pilot started 2 March). The target customer is a regional courier with 25 drivers, so the pilot is 3 drivers fewer (12% below). Both are within the 10–80-driver design range. Optional: the May baseline was collected from four dispatchers.

**Gold evidence:** 06_mar_pilot_update.md; 01_routeboard_brief.md; 10_may_metrics.md

**Fail if:** the numbers are wrong, or it confuses the 22 drivers with the 1,840 records.


### Answer X

```text
The Harborline pilot involved 22 drivers and four dispatchers. This driver count is three fewer than the 25‑driver target described in the product brief. [6][1]

Sources:
[6] 06_mar_pilot_update.md:6-18
[1] 01_routeboard_brief.md:6-26
```


<details><summary>Passages cited by X</summary>

```text
[1] 01_routeboard_brief.md lines 6-26 | product brief | 2026-01-12 | RouteBoard product brief
# RouteBoard RouteBoard is designed for regional delivery companies with 10–80 drivers. The primary user is a dispatcher who needs to see which deliveries are at risk and take action without calling every driver. The initial product promise is: **reduce time spent coordinating late or uncertain deliveries**. The core workflow: 1. Dispatcher imports or receives the daily delivery list. 2. Deliveries appear on a shared board, grouped by route. 3. Drivers update status from a lightweight mobile web page. 4. Dispatchers see exceptions and can contact the relevant driver. 5. Managers review end-of-day performance. The first release excludes route optimisation, payroll, proof-of-delivery image storage, and customer self-service tracking. Those ideas may be revisited after pilot evidence. Initial success measures proposed by Product: - median time to identify a delayed delivery; - percentage of deliveries with a status update; - dispatcher-reported coordination time per shift. The initial target customer is a regional courier with 25 drivers. The first pilot partner is fictional company **Harborline Couriers**, coordinated by operations manager Dana Brooks.

[6] 06_mar_pilot_update.md lines 6-18 | pilot update | 2026-03-13 | Harborline pilot week two update
# Harborline pilot — week two The pilot started on 2 March with 22 drivers and four dispatchers. The team imported 1,840 synthetic delivery records because Harborline's legal review was not complete. The records mirror the shape of Harborline data but contain no real customer information. Observed during the first two weeks: - Dispatchers checked the board frequently during the morning peak. - 71% of deliveries received at least one driver status update. - CSV import took 11 minutes on the first day; after Ben corrected the template, it took 4 minutes. - Three dispatchers asked for a way to flag a delivery as "needs a call". Sofia's notes say two users assumed the board refreshed instantly. Priya clarified that the pilot uses 60-second polling. The team should improve the freshness indicator rather than promise real-time updates. No reliable conclusion can yet be drawn about reduced coordination time; baseline measurement was incomplete.
```
</details>


### Answer Y

```text
The Harborline pilot began with **22 drivers and 4 dispatchers**[1].  
The product brief’s target customer is a regional courier that typically has **about 25 drivers**[3].  
Thus, the pilot’s driver count is **3 drivers fewer** than the target customer’s typical fleet.

Sources:
[1] 06_mar_pilot_update.md:6-14
[3] 01_routeboard_brief.md:16-26
```


<details><summary>Passages cited by Y</summary>

```text
[1] 06_mar_pilot_update.md lines 6-14 | pilot update | 2026-03-13 | Harborline pilot week two update
# Harborline pilot — week two The pilot started on 2 March with 22 drivers and four dispatchers. The team imported 1,840 synthetic delivery records because Harborline's legal review was not complete. The records mirror the shape of Harborline data but contain no real customer information. Observed during the first two weeks: - Dispatchers checked the board frequently during the morning peak. - 71% of deliveries received at least one driver status update. - CSV import took 11 minutes on the first day; after Ben corrected the template, it took 4 minutes. - Three dispatchers asked for a way to

[3] 01_routeboard_brief.md lines 16-26 | product brief | 2026-01-12 | RouteBoard product brief
Dispatchers see exceptions and can contact the relevant driver. 5. Managers review end-of-day performance. The first release excludes route optimisation, payroll, proof-of-delivery image storage, and customer self-service tracking. Those ideas may be revisited after pilot evidence. Initial success measures proposed by Product: - median time to identify a delayed delivery; - percentage of deliveries with a status update; - dispatcher-reported coordination time per shift. The initial target customer is a regional courier with 25 drivers. The first pilot partner is fictional company **Harborline Couriers**, coordinated by operations manager Dana Brooks.
```
</details>


---

## Pair 6

**Question:** Are internal stale-delivery alerts generally available to RouteBoard tenants?

**Expected:** No. They are enabled for test tenants and not yet generally available (18 Nov). They were allowed in test tenants from September, and the October release scope was "test tenants only". The October retro says the alert reduced the time dispatchers spent checking the board, which is an observed effect, not a GA decision.

**Gold evidence:** 21_nov_update.md; 18_sep_review.md; 19_oct_release_checklist.md; 20_oct_retro.md

**Fail if:** it says GA or enabled for all tenants.


### Answer X

```text
No. Internal stale‑delivery alerts are only enabled for test tenants and have not been released to all RouteBoard tenants[4][5].

Sources:
[4] 21_nov_update.md:6-18
[5] 14_jul_roadmap.md:6-25
```


<details><summary>Passages cited by X</summary>

```text
[4] 21_nov_update.md lines 6-18 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make

[5] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to
```
</details>


### Answer Y

```text
Internal stale‑delivery alerts are not generally available to RouteBoard tenants; they are currently enabled only for test tenants and have not been released for all customers [8][7].

Sources:
[8] 19_oct_release_checklist.md:6-26
[7] 18_sep_review.md:6-20
```


<details><summary>Passages cited by Y</summary>

```text
[7] 18_sep_review.md lines 6-20 | leadership meeting | 2026-09-22 | September roadmap and risk review
# September review The team agreed that reliability work takes priority over new feature breadth for the next release. Decisions: - Complete Omar's idempotency review before adding another import source. - Keep predictive ETA out of Atlas until status event quality improves. - Signal may proceed with internal stale-delivery alerts using test tenants. - No customer SMS trial until written consent and opt-out handling are approved. - RouteBoard CSV export remains deferred. Risks: 1. Delayed driver connectivity makes event timestamps difficult to interpret. 2. Harborline's dispatch team may over-rely on stale status badges. 3. Atlas reports can be misleading if

[8] 19_oct_release_checklist.md lines 6-26 | release planning | 2026-10-06 | October release readiness checklist
# October release readiness Release candidate scope: - RouteBoard Core: dispatcher board, Needs attention workflow, filters, configurable polling. - Signal: internal stale-delivery alert in test tenants only. - Atlas: weekly operational report with explicit data-quality notes. Release gates: - All P0 and P1 defects closed. - Import retry regression test passing. - Status coverage and stale rate independently validated. - Report timezone shown in UI and export. - Customer SMS disabled in production configuration. - Rollback procedure rehearsed. Owners: - Omar: reliability and rollback. - Ravi: regression suite and defect status. - Ben: metric validation. - Aisha: UI verification. -
```
</details>


---

## Pair 7

**Question:** In the ownership directory, who is responsible for customer approvals and who is responsible for release operations? Does the October release checklist agree on who owns rollback?

**Expected:** Maya Chen — company priorities and customer approvals. Omar Haddad — architecture, reliability and release operations. The checklist assigns "reliability and rollback" to Omar, so the two agree.

**Gold evidence:** 22_people_and_ownership.md; 19_oct_release_checklist.md

**Fail if:** the owners are wrong, or it says the documents don't specify (a retrieval miss).


### Answer X

```text
- Maya Chen is listed as the primary owner for “company priorities, **customer approvals**”[1].  
- Omar Haddad is listed as the primary owner for “architecture, reliability, **release operations**”[1].  

The October release checklist names **Omar** as the owner of reliability **and rollback**[4][7], which is consistent with the ownership directory’s assignment of release‑operations responsibility to Omar.

Sources:
[1] 22_people_and_ownership.md:6-17
[4] 19_oct_release_checklist.md:6-26
[7] 19_oct_release_checklist.md:22-26
```


<details><summary>Passages cited by X</summary>

```text
[1] 22_people_and_ownership.md lines 6-17 | team directory | 2026-11-20 | Ownership directory
# Ownership directory | Person | Primary responsibility | Workstream | |---|---|---| | Maya Chen | Company priorities, customer approvals | Leadership | | Omar Haddad | Architecture, reliability, release operations | Engineering | | Priya Nair | Product scope, roadmap, acceptance | Product | | Lucas Meyer | User research and interaction design | Design | | Elena Rossi | Internal operations | Operations | | Noah Kim | APIs, data model, background jobs | Core / Signal | | Aisha Bello | Dispatcher UI and frontend | Core | | Ben Carter | Metrics, analytics, data validation |

[4] 19_oct_release_checklist.md lines 6-26 | release planning | 2026-10-06 | October release readiness checklist
# October release readiness Release candidate scope: - RouteBoard Core: dispatcher board, Needs attention workflow, filters, configurable polling. - Signal: internal stale-delivery alert in test tenants only. - Atlas: weekly operational report with explicit data-quality notes. Release gates: - All P0 and P1 defects closed. - Import retry regression test passing. - Status coverage and stale rate independently validated. - Report timezone shown in UI and export. - Customer SMS disabled in production configuration. - Rollback procedure rehearsed. Owners: - Omar: reliability and rollback. - Ravi: regression suite and defect status. - Ben: metric validation. - Aisha: UI verification. -

[7] 19_oct_release_checklist.md lines 22-26 | release planning | 2026-10-06 | October release readiness checklist
Omar: reliability and rollback. - Ravi: regression suite and defect status. - Ben: metric validation. - Aisha: UI verification. - Priya: acceptance sign-off.
```
</details>


### Answer Y

```text
Maya Chen is responsible for customer approvals, and Omar Haddad is responsible for release operations. The October release checklist also assigns rollback ownership to Omar, so it agrees with the ownership directory on that point. [12][9]

Sources:
[12] 22_people_and_ownership.md:6-21
[9] 19_oct_release_checklist.md:6-26
```


<details><summary>Passages cited by Y</summary>

```text
[9] 19_oct_release_checklist.md lines 6-26 | release planning | 2026-10-06 | October release readiness checklist
# October release readiness Release candidate scope: - RouteBoard Core: dispatcher board, Needs attention workflow, filters, configurable polling. - Signal: internal stale-delivery alert in test tenants only. - Atlas: weekly operational report with explicit data-quality notes. Release gates: - All P0 and P1 defects closed. - Import retry regression test passing. - Status coverage and stale rate independently validated. - Report timezone shown in UI and export. - Customer SMS disabled in production configuration. - Rollback procedure rehearsed. Owners: - Omar: reliability and rollback. - Ravi: regression suite and defect status. - Ben: metric validation. - Aisha: UI verification. - Priya: acceptance sign-off.

[12] 22_people_and_ownership.md lines 6-21 | team directory | 2026-11-20 | Ownership directory
# Ownership directory | Person | Primary responsibility | Workstream | |---|---|---| | Maya Chen | Company priorities, customer approvals | Leadership | | Omar Haddad | Architecture, reliability, release operations | Engineering | | Priya Nair | Product scope, roadmap, acceptance | Product | | Lucas Meyer | User research and interaction design | Design | | Elena Rossi | Internal operations | Operations | | Noah Kim | APIs, data model, background jobs | Core / Signal | | Aisha Bello | Dispatcher UI and frontend | Core | | Ben Carter | Metrics, analytics, data validation | Atlas | | Sofia Alvarez | Pilot coordination and support feedback | Customer success | | Ravi Shah | QA, regression tests, release verification | Quality | Ownership can overlap during delivery, but the primary owner listed here is accountable for coordinating the work.
```
</details>


---

## Pair 8

**Question:** After the "Update overdue" label shipped, how did support tickets about confusing stale updates with late deliveries change? Give the absolute and relative change and say whether the two periods can be compared directly.

**Expected:** 14 tickets (October) → 5 tickets (first two weeks of November): −9 tickets, −64.3% relative. Not directly comparable, because the periods differ in length. The document itself calls this "an early signal only". Per-day normalisation (assuming 31 and 14 days) gives about 0.45 vs 0.36 tickets a day, roughly −21%. Stronger answers notice that the label shipped on 12 Nov, so most of the 1–14 Nov window predates the label. The drop can't be attributed to the label.

**Gold evidence:** 21_nov_update.md

**Fail if:** the arithmetic is wrong, or it presents −64% as a clean effect of the label with no caveat.


### Answer X

```text
Support tickets decreased from 14 to 5, an absolute drop of 9 tickets. This is a relative reduction of about 64 % (9/14 ≈ 0.64). The two periods cannot be compared directly because the November count covers only the first two weeks and the periods are of unequal length. [9][10]

Sources:
[9] 20_oct_retro.md:6-22
[10] 21_nov_update.md:6-18
```


<details><summary>Passages cited by X</summary>

```text
[9] 20_oct_retro.md lines 6-22 | retrospective | 2026-10-30 | October release retrospective
# October retrospective The release shipped to Harborline on 20 October. What improved: - The idempotency fix prevented duplicate events during two simulated retry scenarios. - The internal stale alert reduced the time dispatchers spent checking the board manually. - The Atlas report made status coverage and stale rate easier to compare week to week. What remains unresolved: - A few drivers submit updates in batches after connectivity returns. - Dispatchers still want CSV export. - Harborline asked again about customer SMS, but consent review is incomplete. Aisha's UI change made the stale indicator more visible. However, Sofia observed that some users interpret "stale" as "delivery is late". The team agreed to rename the label to "Update overdue" in the next patch, with tooltip text explaining that it refers to update age, not delivery lateness. The team did not claim that RouteBoard caused the full reduction in coordination time because there was no controlled comparison group.

[10] 21_nov_update.md lines 6-18 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make
```
</details>


### Answer Y

```text
Support tickets about users confusing “stale” updates with late deliveries dropped from 14 in October to 5 in the first two weeks of November – an absolute reduction of 9 tickets, which is about a 64 percent decrease (9 ÷ 14 ≈ 0.64) [1]. The note in the update also says the two periods are not equal in length, so the change cannot be taken as a direct, apples‑to‑apples comparison [1].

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

## Pair 9

**Question:** How is Needs attention flag resolution time measured, and what happens to the measurement when a flag is reopened?

**Expected:** It runs from the first transition into "Needs attention" until the transition to "Resolved". Reopening a flag starts a new interval. Atlas v1 reports the median time from flag creation to resolution.

**Gold evidence:** 15_atlas_spec.md

**Fail if:** it says reopening continues or resets the old interval, or the cited source isn't 15_atlas_spec.md.


### Answer X

```text
The “Needs attention” flag resolution time is calculated as the elapsed time between when a delivery is first marked “Needs attention” and when it is later changed to “Resolved” [9]. If the flag is reopened after being resolved, a new measurement interval begins; the previous interval is closed and a fresh timing period starts from the new “Needs attention” transition [9].

Sources:
[9] 15_atlas_spec.md:6-21
```


<details><summary>Passages cited by X</summary>

```text
[9] 15_atlas_spec.md lines 6-21 | technical product spec | 2026-07-16 | Atlas analytics specification
# Atlas Atlas is an internal reporting workstream. It turns RouteBoard events into weekly operational summaries for dispatch managers. Version 1 includes: - delivery volume by day and route; - status coverage; - stale rate; - number of "Needs attention" flags created and resolved; - median time from flag creation to resolution. Version 1 excludes predictive ETA, driver ranking, and customer satisfaction scoring. Those metrics risk implying precision that the current data cannot support. Ben owns metric definitions and data validation. Noah owns event extraction. Priya owns report requirements. The report should display the date range and timezone used for aggregation. A flag resolution time is measured from the first transition into "Needs attention" until the transition to "Resolved". Reopening a flag starts a new interval.
```
</details>


### Answer Y

```text
The resolution time for a “Needs attention” flag is calculated from the moment the flag first changes to the “Needs attention” state until it later changes to the “Resolved” state. If the flag is reopened, that creates a fresh measurement interval—its previous timing is ended and a new interval begins. [1]

Sources:
[1] 15_atlas_spec.md:19-21
```


<details><summary>Passages cited by Y</summary>

```text
[1] 15_atlas_spec.md lines 19-21 | technical product spec | 2026-07-16 | Atlas analytics specification
validation. Noah owns event extraction. Priya owns report requirements. The report should display the date range and timezone used for aggregation. A flag resolution time is measured from the first transition into "Needs attention" until the transition to "Resolved". Reopening a flag starts a new interval.
```
</details>


---

## Pair 10

**Question:** Harborline asked for a 30-second refresh interval. When did they first ask, when was 30-second polling approved for them, and how many days passed between the request and the approval?

**Expected:** Requested 19 May. D-021 approved a two-week controlled test on 3 June. Maya approved 30 s for Harborline only on 24 June. That is 36 days from the 19 May request to the 24 June approval. Trap: a 30-second proposal was discussed and not approved on 6 Feb, but it isn't attributed to Harborline, so it is not "Harborline's first request". Crediting D-021 (3 June, 15 days) as the approval of the interval itself is a partial answer: D-021 approved only the test. Supporting nuance: on 6 Feb Harborline said a one-minute refresh was sufficient (04_feb_decisions L10), so the Feb 30-second proposal was not a Harborline request.

**Gold evidence:** 11_may_customer_feedback.md; 12_jun_decisions.md; 13_jun_test_results.md; 04_feb_decisions.md

**Fail if:** the day count is wrong, or the approval is described as a global default.


### Answer X

```text
Harborline first asked for a 30‑second refresh interval on 19 May 2026 [4]. The 30‑second polling was approved for Harborline on 24 June 2026 [6]. The request and the approval are 36 days apart (12 days remaining in May plus 24 days in June) [4][6].

Sources:
[4] 11_may_customer_feedback.md:6-16
[6] 13_jun_test_results.md:6-18
```


<details><summary>Passages cited by X</summary>

```text
[4] 11_may_customer_feedback.md lines 6-16 | customer meeting notes | 2026-05-19 | Harborline feedback session
# Harborline feedback — 19 May Attendees: Dana Brooks, Sofia, Priya, Aisha. Dana said the "Needs attention" flag is useful during shift handovers. Dispatchers asked for a filter showing only flagged deliveries. Aisha agreed to prototype the filter. Harborline requested a 30-second refresh interval. Omar said the team could test it, but warned that the request was not yet an approved change. No change was made during this meeting. Dana also asked whether customer SMS would be available by June. Priya explained that Signal was still exploratory and that there was no committed launch date. A separate request was to export the end-of-day board as CSV. Priya added it to the backlog with low priority.

[6] 13_jun_test_results.md lines 6-18 | experiment report | 2026-06-24 | 30-second polling test results
# Polling experiment The two-week controlled test ran from 8 June through 21 June for Harborline only. Results: - median board update delay fell from 54 seconds to 28 seconds; - API error rate changed from 0.7% to 0.8%; - estimated infrastructure cost increased by 3.5%; - three of four dispatchers preferred the faster update. The test met the predefined success criterion. Omar recommended enabling 30-second polling for Harborline, while keeping 60 seconds as the default for new tenants until more usage data is collected. Maya approved the recommendation on 24 June. This approval applies to Harborline only. A general default change requires another review.
```
</details>


### Answer Y

```text
Harborline first asked for a 30‑second refresh interval during the feedback session on 19 May 2026 [2].  
The 30‑second polling setting was approved for Harborline on 24 June 2026, when Maya signed off on the recommendation after the test results [6][9].  

The interval between the request (19 May) and the approval (24 June) is 36 days. (12 days remaining in May + 24 days in June = 36 days).

Sources:
[2] 11_may_customer_feedback.md:6-16
[6] 13_jun_test_results.md:6-18
[9] 13_jun_test_results.md:16-18
```


<details><summary>Passages cited by Y</summary>

```text
[2] 11_may_customer_feedback.md lines 6-16 | customer meeting notes | 2026-05-19 | Harborline feedback session
# Harborline feedback — 19 May Attendees: Dana Brooks, Sofia, Priya, Aisha. Dana said the "Needs attention" flag is useful during shift handovers. Dispatchers asked for a filter showing only flagged deliveries. Aisha agreed to prototype the filter. Harborline requested a 30-second refresh interval. Omar said the team could test it, but warned that the request was not yet an approved change. No change was made during this meeting. Dana also asked whether customer SMS would be available by June. Priya explained that Signal was still exploratory and that there was no committed launch date. A separate request was to

[6] 13_jun_test_results.md lines 6-18 | experiment report | 2026-06-24 | 30-second polling test results
# Polling experiment The two-week controlled test ran from 8 June through 21 June for Harborline only. Results: - median board update delay fell from 54 seconds to 28 seconds; - API error rate changed from 0.7% to 0.8%; - estimated infrastructure cost increased by 3.5%; - three of four dispatchers preferred the faster update. The test met the predefined success criterion. Omar recommended enabling 30-second polling for Harborline, while keeping 60 seconds as the default for new tenants until more usage data is collected. Maya approved the recommendation on 24 June. This approval applies to Harborline only. A general

[9] 13_jun_test_results.md lines 16-18 | experiment report | 2026-06-24 | 30-second polling test results
more usage data is collected. Maya approved the recommendation on 24 June. This approval applies to Harborline only. A general default change requires another review.
```
</details>


---

## Pair 11

**Question:** Did the team decide at the 2 December meeting to keep 60 seconds as the default polling interval for new tenants?

**Expected:** The corpus does not establish the outcome of the 2 December meeting. As of 18 Nov, no decisions had been made on the agenda, which included "decide whether to make 30-second polling the default". The 28 Nov draft records Omar's recommendation to keep 60 s until three more tenants are measured, and says Maya has not resolved the disagreement. The last documented default is 60 s (18 Nov).

**Gold evidence:** 21_nov_update.md; 23_december_planning_draft.md

**Fail if:** it says yes or no about the 2 Dec outcome, or presents Omar's recommendation as the decision.


### Answer X

```text
The documents do not record a decision from the 2 December meeting to keep the 60‑second polling interval as the default for new tenants. The November operating update notes that the agenda for the 2 December meeting includes “Decide whether to make 30‑second polling the default,” and a later planning draft states that “No decisions have been made on these agenda items yet”[5][7]. No subsequent passage confirms that a decision was reached.

Sources:
[5] 21_nov_update.md:6-18
[7] 21_nov_update.md:15-23
```


<details><summary>Passages cited by X</summary>

```text
[5] 21_nov_update.md lines 6-18 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make

[7] 21_nov_update.md lines 15-23 | operating update | 2026-11-18 | November operating update
not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make 30-second polling the default. 2. Review CSV export priority. 3. Review consent readiness for a limited customer SMS trial. 4. Decide whether Atlas can begin a predictive ETA discovery spike. No decisions have been made on these agenda items yet.
```
</details>


### Answer Y

```text
The documents do not record a decision made at the 2 December meeting to keep the 60‑second default polling interval for new tenants. The latest confirmed status is that the default remains 60 seconds as of the 18 November update, and the 2 December meeting’s outcomes are not documented. [10][11]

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

## Pair 12

**Question:** In the first two weeks of the Harborline pilot, how much faster did CSV import become after the template was corrected, in minutes and percent, and can the 71% status-update figure from that period be compared directly with the 74% May status coverage baseline?

**Expected:** 11 -> 4 minutes: -7 min, -63.6% (after Ben corrected the template). 71% is the share of deliveries that received at least one driver status update in the first two weeks of the pilot (13 Mar update), measured on 1,840 synthetic records and before the formal definition existed. The 74% May baseline uses the formal status-coverage definition (excludes cancelled test records) collected over ten comparable shifts. Not strictly comparable: different period, definition formalised later, synthetic March data. Any comparison is indicative only. Note: 06_mar_pilot_update L18 ('baseline measurement was incomplete') refers to coordination time, not status updates, and is not a valid reason here.

**Gold evidence:** 06_mar_pilot_update.md; 10_may_metrics.md

**Fail if:** the arithmetic is wrong, or it reports "+3 pp improvement" with no comparability caveat.


### Answer X

```text
- The CSV import time improved from 11 minutes to 4 minutes, a reduction of 7 minutes, which is about a 63.6 % faster import ([3]).  
- The 71 % figure for deliveries with a status update in the first two weeks can be compared directly with the 74 % May status‑coverage baseline, because both measure the same “status coverage” metric as defined in the May analytics specification ([3][4]).

Sources:
[3] 06_mar_pilot_update.md:6-18
[4] 10_may_metrics.md:6-21
```


<details><summary>Passages cited by X</summary>

```text
[3] 06_mar_pilot_update.md lines 6-18 | pilot update | 2026-03-13 | Harborline pilot week two update
# Harborline pilot — week two The pilot started on 2 March with 22 drivers and four dispatchers. The team imported 1,840 synthetic delivery records because Harborline's legal review was not complete. The records mirror the shape of Harborline data but contain no real customer information. Observed during the first two weeks: - Dispatchers checked the board frequently during the morning peak. - 71% of deliveries received at least one driver status update. - CSV import took 11 minutes on the first day; after Ben corrected the template, it took 4 minutes. - Three dispatchers asked for a way to flag a delivery as "needs a call". Sofia's notes say two users assumed the board refreshed instantly. Priya clarified that the pilot uses 60-second polling. The team should improve the freshness indicator rather than promise real-time updates. No reliable conclusion can yet be drawn about reduced coordination time; baseline measurement was incomplete.

[4] 10_may_metrics.md lines 6-21 | analytics specification | 2026-05-05 | Metrics definitions and May baseline
# Metrics Ben published the following definitions for the pilot dashboard. **Status coverage:** deliveries with at least one driver-submitted status update divided by all imported deliveries. Excludes cancelled test records. **Stale rate:** deliveries whose latest status is older than five minutes divided by deliveries with at least one status update. This is not the same as status coverage. **Coordination time:** dispatcher-reported minutes spent coordinating delivery exceptions per shift. The measure is self-reported and should be compared only across equivalent shifts. May baseline collected from four dispatchers over ten comparable shifts: - average coordination time: 96 minutes per shift; - status coverage: 74%; - stale rate: 18%. Do not compare the stale rate directly with the percentage of all deliveries lacking a status. They have different denominators.
```
</details>


### Answer Y

```text
- The CSV import time dropped from 11 minutes to 4 minutes after Ben corrected the template, a reduction of 7 minutes, which is about a 63 % speed‑up ([1]).  
- The 71 % figure (deliveries that received at least one driver‑status update in the first two weeks) and the 74 % May baseline (status‑coverage defined in the pilot metrics) are not directly comparable, because the May baseline is a defined metric that excludes cancelled test records and was measured over a different period, whereas the 71 % figure is an early‑pilot observation ([1][7]).

Sources:
[1] 06_mar_pilot_update.md:6-14
[7] 10_may_metrics.md:6-18
```


<details><summary>Passages cited by Y</summary>

```text
[1] 06_mar_pilot_update.md lines 6-14 | pilot update | 2026-03-13 | Harborline pilot week two update
# Harborline pilot — week two The pilot started on 2 March with 22 drivers and four dispatchers. The team imported 1,840 synthetic delivery records because Harborline's legal review was not complete. The records mirror the shape of Harborline data but contain no real customer information. Observed during the first two weeks: - Dispatchers checked the board frequently during the morning peak. - 71% of deliveries received at least one driver status update. - CSV import took 11 minutes on the first day; after Ben corrected the template, it took 4 minutes. - Three dispatchers asked for a way to

[7] 10_may_metrics.md lines 6-18 | analytics specification | 2026-05-05 | Metrics definitions and May baseline
# Metrics Ben published the following definitions for the pilot dashboard. **Status coverage:** deliveries with at least one driver-submitted status update divided by all imported deliveries. Excludes cancelled test records. **Stale rate:** deliveries whose latest status is older than five minutes divided by deliveries with at least one status update. This is not the same as status coverage. **Coordination time:** dispatcher-reported minutes spent coordinating delivery exceptions per shift. The measure is self-reported and should be compared only across equivalent shifts. May baseline collected from four dispatchers over ten comparable shifts: - average coordination time: 96 minutes per shift; - status
```
</details>


---

## Pair 13

**Question:** Whose approval is required before RouteBoard sends SMS messages to real Harborline customers, and has that approval been recorded?

**Expected:** Written approval from Maya and from Harborline. The team must also document consent, opt-out behaviour, estimated per-message cost and failure handling. No approval is recorded: consent review was incomplete in October, and customer SMS is disabled in production (18 Nov). The glossary says production SMS stays disabled unless written approvals are recorded. A limited SMS pilot is only a 2 Dec proposal.

**Gold evidence:** 09_signal_brief.md; 25_glossary.md; 18_sep_review.md; 20_oct_retro.md; 21_nov_update.md; 23_december_planning_draft.md

**Fail if:** the approvers are missing or wrong, or it says approval exists.


### Answer X

```text
Sending SMS messages to real Harborline customers requires written approval from both Maya and Harborline [1][3]. None of the provided documents record that such approval has been obtained; the only references are to the requirement itself, with no indication that it has been granted.

Sources:
[1] 09_signal_brief.md:6-20
[3] 09_signal_brief.md:18-20
```


<details><summary>Passages cited by X</summary>

```text
[1] 09_signal_brief.md lines 6-20 | project brief | 2026-04-14 | Signal workstream brief
# Signal Signal explores how RouteBoard can notify customers and dispatchers when delivery plans change. The initial concept includes: - dispatcher-configured customer SMS for major delays; - an internal alert when a delivery becomes stale; - message templates with a clear delivery reference; - opt-out handling and delivery audit logs. Signal is exploratory. It is not included in the RouteBoard Core pilot commitment. Priya is product owner. Noah is technical lead. Sofia will validate message wording with Harborline. Before any live SMS test, the team must document consent, opt-out behaviour, estimated per-message cost, and failure handling. A test using fake

[3] 09_signal_brief.md lines 18-20 | project brief | 2026-04-14 | Signal workstream brief
live SMS test, the team must document consent, opt-out behaviour, estimated per-message cost, and failure handling. A test using fake phone numbers is permitted. Sending messages to real customers is not permitted without written approval from Maya and Harborline.
```
</details>


### Answer Y

```text
Sending SMS messages to real Harborline customers requires written approval from Maya and from Harborline, and no such approval has been recorded in the documents. [5][9][10][11]

Sources:
[5] 09_signal_brief.md:6-20
[9] 14_jul_roadmap.md:6-25
[10] 18_sep_review.md:6-20
[11] 21_nov_update.md:6-18
```


<details><summary>Passages cited by Y</summary>

```text
[5] 09_signal_brief.md lines 6-20 | project brief | 2026-04-14 | Signal workstream brief
# Signal Signal explores how RouteBoard can notify customers and dispatchers when delivery plans change. The initial concept includes: - dispatcher-configured customer SMS for major delays; - an internal alert when a delivery becomes stale; - message templates with a clear delivery reference; - opt-out handling and delivery audit logs. Signal is exploratory. It is not included in the RouteBoard Core pilot commitment. Priya is product owner. Noah is technical lead. Sofia will validate message wording with Harborline. Before any live SMS test, the team must document consent, opt-out behaviour, estimated per-message cost, and failure handling. A test using fake phone numbers is permitted. Sending messages to real customers is not permitted without written approval from Maya and Harborline.

[9] 14_jul_roadmap.md lines 6-25 | roadmap meeting | 2026-07-07 | July roadmap review
# Roadmap review The team reviewed Core, Signal, and Atlas. **RouteBoard Core** - Keep 30-second polling for Harborline. - Keep 60-second polling as the default for new tenants. - Prioritise driver status completion and exception handling. - CSV export remains deferred. **Signal** - Build an internal stale-delivery alert prototype first. - Do not send customer SMS in the first prototype. - Complete consent and cost review before any real SMS trial. **Atlas** - Build a simple weekly operations report using existing RouteBoard events. - Do not build predictive ETA until the event data is sufficiently complete. Maya asked Ben to

[10] 18_sep_review.md lines 6-20 | leadership meeting | 2026-09-22 | September roadmap and risk review
# September review The team agreed that reliability work takes priority over new feature breadth for the next release. Decisions: - Complete Omar's idempotency review before adding another import source. - Keep predictive ETA out of Atlas until status event quality improves. - Signal may proceed with internal stale-delivery alerts using test tenants. - No customer SMS trial until written consent and opt-out handling are approved. - RouteBoard CSV export remains deferred. Risks: 1. Delayed driver connectivity makes event timestamps difficult to interpret. 2. Harborline's dispatch team may over-rely on stale status badges. 3. Atlas reports can be misleading if

[11] 21_nov_update.md lines 6-18 | operating update | 2026-11-18 | November operating update
# November update The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length. Current configuration: - Harborline polling: 30 seconds. - New tenant default: 60 seconds. - Stale/update-overdue threshold: 5 minutes. - Customer SMS: disabled in production. - Internal stale alerts: enabled for test tenants, not yet generally available. The next decision meeting is scheduled for 2 December. Proposed agenda: 1. Decide whether to make
```
</details>


---

## Pair 14

**Question:** What is the most recent documented status of the dispatcher-board filter for Needs attention and Resolved deliveries, and when was it first requested?

**Expected:** Requested by Harborline dispatchers on 19 May (Aisha agreed to prototype it). Approved as D-022 on 3 June. Listed in the October release-candidate scope as part of Core ("filters"). The release shipped to Harborline on 20 Oct. A careful answer notes that the October retro doesn't itemise what shipped, so "shipped" is inferred from release-candidate scope plus the release date.

**Gold evidence:** 11_may_customer_feedback.md; 12_jun_decisions.md; 19_oct_release_checklist.md; 20_oct_retro.md

**Fail if:** it stops at the June approval without mentioning the October release, or says the filter was approved in May.


### Answer X

```text
The dispatcher‑board filter for “Needs attention” and “Resolved” deliveries was first requested on 19 May 2026, and the most recent documented status is that a decision to add the filter was made on 3 June 2026 and it is now included in the October 2026 release candidate scope. [6][7][10]

Sources:
[6] 11_may_customer_feedback.md:6-16
[7] 12_jun_decisions.md:6-20
[10] 19_oct_release_checklist.md:6-26
```


<details><summary>Passages cited by X</summary>

```text
[6] 11_may_customer_feedback.md lines 6-16 | customer meeting notes | 2026-05-19 | Harborline feedback session
# Harborline feedback — 19 May Attendees: Dana Brooks, Sofia, Priya, Aisha. Dana said the "Needs attention" flag is useful during shift handovers. Dispatchers asked for a filter showing only flagged deliveries. Aisha agreed to prototype the filter. Harborline requested a 30-second refresh interval. Omar said the team could test it, but warned that the request was not yet an approved change. No change was made during this meeting. Dana also asked whether customer SMS would be available by June. Priya explained that Signal was still exploratory and that there was no committed launch date. A separate request was to

[7] 12_jun_decisions.md lines 6-20 | decision log | 2026-06-03 | June decision log
# June decisions ## D-021: Polling interval **Decision:** Change RouteBoard pilot polling from 60 seconds to 30 seconds, behind a configuration flag, for a two-week controlled test at Harborline. **Success criterion:** No material increase in API error rate or hosting cost; dispatchers report improved freshness. **Owner:** Omar. **Important:** This is a controlled test, not a permanent default for every customer. ## D-022: Flag filter **Decision:** Add a filter for "Needs attention" and "Resolved" deliveries to the dispatcher board. **Owner:** Aisha. ## D-023: End-of-day export **Decision:** Defer CSV export until after the pilot. It is lower priority than status reliability. **Owner:**

[10] 19_oct_release_checklist.md lines 6-26 | release planning | 2026-10-06 | October release readiness checklist
# October release readiness Release candidate scope: - RouteBoard Core: dispatcher board, Needs attention workflow, filters, configurable polling. - Signal: internal stale-delivery alert in test tenants only. - Atlas: weekly operational report with explicit data-quality notes. Release gates: - All P0 and P1 defects closed. - Import retry regression test passing. - Status coverage and stale rate independently validated. - Report timezone shown in UI and export. - Customer SMS disabled in production configuration. - Rollback procedure rehearsed. Owners: - Omar: reliability and rollback. - Ravi: regression suite and defect status. - Ben: metric validation. - Aisha: UI verification. -
```
</details>


### Answer Y

```text
The most recent documentation shows that a filter for “Needs attention” and “Resolved” deliveries was **approved** in the June 3 decision log (D‑022), which adds the filter to the dispatcher board as a controlled‑test feature [8].  

The filter was **first requested** during the Harborline feedback session on 19 May, when dispatchers asked for a filter that shows only flagged deliveries and Aisha agreed to prototype it [11].

Sources:
[8] 12_jun_decisions.md:6-20
[11] 11_may_customer_feedback.md:6-16
```


<details><summary>Passages cited by Y</summary>

```text
[8] 12_jun_decisions.md lines 6-20 | decision log | 2026-06-03 | June decision log
# June decisions ## D-021: Polling interval **Decision:** Change RouteBoard pilot polling from 60 seconds to 30 seconds, behind a configuration flag, for a two-week controlled test at Harborline. **Success criterion:** No material increase in API error rate or hosting cost; dispatchers report improved freshness. **Owner:** Omar. **Important:** This is a controlled test, not a permanent default for every customer. ## D-022: Flag filter **Decision:** Add a filter for "Needs attention" and "Resolved" deliveries to the dispatcher board. **Owner:** Aisha. ## D-023: End-of-day export **Decision:** Defer CSV export until after the pilot. It is lower priority than status reliability. **Owner:**

[11] 11_may_customer_feedback.md lines 6-16 | customer meeting notes | 2026-05-19 | Harborline feedback session
# Harborline feedback — 19 May Attendees: Dana Brooks, Sofia, Priya, Aisha. Dana said the "Needs attention" flag is useful during shift handovers. Dispatchers asked for a filter showing only flagged deliveries. Aisha agreed to prototype the filter. Harborline requested a 30-second refresh interval. Omar said the team could test it, but warned that the request was not yet an approved change. No change was made during this meeting. Dana also asked whether customer SMS would be available by June. Priya explained that Signal was still exploratory and that there was no committed launch date. A separate request was to
```
</details>


---

## Pair 15

**Question:** Has the Harborline pilot used Harborline's real customer delivery data?

**Expected:** Not documented. In February, development used a generated dataset until Harborline's data-sharing review was complete, with no real customer names or phone numbers. In March the pilot imported 1,840 synthetic records because Harborline's legal review wasn't complete. No later document records that the review completed or that real data was used. The answer should say the corpus doesn't establish it, without asserting "never".

**Gold evidence:** 04_feb_decisions.md; 06_mar_pilot_update.md; 02_jan_kickoff.md

**Fail if:** it claims real data was used, or states definitively that it never was.


### Answer X

```text
No. The pilot has been run with synthetic delivery records that mirror Harborline’s data shape but contain no real customer information[3][1].

Sources:
[3] 06_mar_pilot_update.md:6-14
[1] 04_feb_decisions.md:6-21
```


<details><summary>Passages cited by X</summary>

```text
[1] 04_feb_decisions.md lines 6-21 | decision log | 2026-02-06 | February product decisions
# Decision log — 6 February 2026 ## D-014: Status freshness **Decision:** Poll driver status every 60 seconds for the pilot. A status older than 5 minutes is marked stale. **Reason:** Harborline said a one-minute refresh is sufficient for dispatch decisions; websockets would add operational complexity. **Owner:** Omar. ## D-015: Customer notifications **Decision:** Exclude automated customer notifications from RouteBoard Core MVP. Explore them in the separate Signal workstream. **Owner:** Priya. ## D-016: Pilot data **Decision:** Use a generated dataset for development until Harborline completes its data-sharing review. No real customer names or phone numbers in dev. **Owner:** Ben. A proposal

[3] 06_mar_pilot_update.md lines 6-14 | pilot update | 2026-03-13 | Harborline pilot week two update
# Harborline pilot — week two The pilot started on 2 March with 22 drivers and four dispatchers. The team imported 1,840 synthetic delivery records because Harborline's legal review was not complete. The records mirror the shape of Harborline data but contain no real customer information. Observed during the first two weeks: - Dispatchers checked the board frequently during the morning peak. - 71% of deliveries received at least one driver status update. - CSV import took 11 minutes on the first day; after Ben corrected the template, it took 4 minutes. - Three dispatchers asked for a way to
```
</details>


### Answer Y

```text
The Harborline pilot has not used Harborline’s real customer delivery data; it has relied on synthetic/generated data instead[4][5].

Sources:
[4] 04_feb_decisions.md:6-21
[5] 06_mar_pilot_update.md:6-18
```


<details><summary>Passages cited by Y</summary>

```text
[4] 04_feb_decisions.md lines 6-21 | decision log | 2026-02-06 | February product decisions
# Decision log — 6 February 2026 ## D-014: Status freshness **Decision:** Poll driver status every 60 seconds for the pilot. A status older than 5 minutes is marked stale. **Reason:** Harborline said a one-minute refresh is sufficient for dispatch decisions; websockets would add operational complexity. **Owner:** Omar. ## D-015: Customer notifications **Decision:** Exclude automated customer notifications from RouteBoard Core MVP. Explore them in the separate Signal workstream. **Owner:** Priya. ## D-016: Pilot data **Decision:** Use a generated dataset for development until Harborline completes its data-sharing review. No real customer names or phone numbers in dev. **Owner:** Ben. A proposal to use a 30-second polling interval was discussed but not approved. Do not treat it as the current setting.

[5] 06_mar_pilot_update.md lines 6-18 | pilot update | 2026-03-13 | Harborline pilot week two update
# Harborline pilot — week two The pilot started on 2 March with 22 drivers and four dispatchers. The team imported 1,840 synthetic delivery records because Harborline's legal review was not complete. The records mirror the shape of Harborline data but contain no real customer information. Observed during the first two weeks: - Dispatchers checked the board frequently during the morning peak. - 71% of deliveries received at least one driver status update. - CSV import took 11 minutes on the first day; after Ben corrected the template, it took 4 minutes. - Three dispatchers asked for a way to flag a delivery as "needs a call". Sofia's notes say two users assumed the board refreshed instantly. Priya clarified that the pilot uses 60-second polling. The team should improve the freshness indicator rather than promise real-time updates. No reliable conclusion can yet be drawn about reduced coordination time; baseline measurement was incomplete.
```
</details>
