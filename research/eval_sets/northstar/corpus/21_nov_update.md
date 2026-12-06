---
title: November operating update
date: 2026-11-18
source: operating update
---
# November update

The "Update overdue" label shipped on 12 November. Support tickets about confusion between stale updates and late deliveries fell from 14 in October to 5 in the first two weeks of November. This is an early signal only; the periods are not equal in length.

Current configuration:
- Harborline polling: 30 seconds.
- New tenant default: 60 seconds.
- Stale/update-overdue threshold: 5 minutes.
- Customer SMS: disabled in production.
- Internal stale alerts: enabled for test tenants, not yet generally available.

The next decision meeting is scheduled for 2 December. Proposed agenda:
1. Decide whether to make 30-second polling the default.
2. Review CSV export priority.
3. Review consent readiness for a limited customer SMS trial.
4. Decide whether Atlas can begin a predictive ETA discovery spike.

No decisions have been made on these agenda items yet.
