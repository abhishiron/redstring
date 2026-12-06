---
title: September incident report
date: 2026-09-09
source: incident review
---
# Incident: duplicate delivery statuses

On 8 September, a retry in the background import worker created duplicate status events for 143 deliveries. The dispatcher board showed some deliveries as updated twice, and Atlas temporarily over-counted status changes.

Impact:
- No customer messages were sent.
- The delivery records themselves were not duplicated.
- The weekly event count was inaccurate until the backfill completed.

Root cause: the import worker retried a batch after a timeout but did not use an idempotency key for each source row.

Resolution:
- Noah added an idempotency key based on import ID and source row number.
- Ravi added a regression test for retrying a partially completed import.
- Ben reran the affected Atlas aggregation after the backfill.

Follow-up: Omar will review idempotency for all background jobs by 18 September.
