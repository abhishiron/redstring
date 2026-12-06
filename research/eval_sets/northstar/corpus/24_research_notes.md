---
title: Technical research notes — event reliability
date: 2026-08-29
source: engineering research
---
# Event reliability research

The team compared three approaches to preventing duplicate events:
1. database uniqueness constraint on a stable event key;
2. idempotency key at the job boundary;
3. deduplication during analytics aggregation.

The chosen approach for the import worker was an idempotency key at the job boundary, with a database constraint as a secondary safeguard. Analytics-only deduplication was rejected as the sole fix because it hides symptoms rather than preventing duplicate writes.

For a source row, the key is derived from the import identifier and row number. If the same job retries, the same key is reused. If a new import contains the same customer reference, it receives a different key because it is a distinct import event.

The team noted that idempotency does not solve delayed connectivity or incorrect source timestamps. Those require separate data-quality handling.
