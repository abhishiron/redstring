---
title: February product decisions
date: 2026-02-06
source: decision log
---
# Decision log — 6 February 2026

## D-014: Status freshness
**Decision:** Poll driver status every 60 seconds for the pilot. A status older than 5 minutes is marked stale.
**Reason:** Harborline said a one-minute refresh is sufficient for dispatch decisions; websockets would add operational complexity.
**Owner:** Omar.

## D-015: Customer notifications
**Decision:** Exclude automated customer notifications from RouteBoard Core MVP. Explore them in the separate Signal workstream.
**Owner:** Priya.

## D-016: Pilot data
**Decision:** Use a generated dataset for development until Harborline completes its data-sharing review. No real customer names or phone numbers in dev.
**Owner:** Ben.

A proposal to use a 30-second polling interval was discussed but not approved. Do not treat it as the current setting.
