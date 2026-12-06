---
title: June decision log
date: 2026-06-03
source: decision log
---
# June decisions

## D-021: Polling interval
**Decision:** Change RouteBoard pilot polling from 60 seconds to 30 seconds, behind a configuration flag, for a two-week controlled test at Harborline.
**Success criterion:** No material increase in API error rate or hosting cost; dispatchers report improved freshness.
**Owner:** Omar.
**Important:** This is a controlled test, not a permanent default for every customer.

## D-022: Flag filter
**Decision:** Add a filter for "Needs attention" and "Resolved" deliveries to the dispatcher board.
**Owner:** Aisha.

## D-023: End-of-day export
**Decision:** Defer CSV export until after the pilot. It is lower priority than status reliability.
**Owner:** Priya.

The customer SMS launch date remains uncommitted.
