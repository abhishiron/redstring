---
title: Atlas analytics specification
date: 2026-07-16
source: technical product spec
---
# Atlas

Atlas is an internal reporting workstream. It turns RouteBoard events into weekly operational summaries for dispatch managers.

Version 1 includes:
- delivery volume by day and route;
- status coverage;
- stale rate;
- number of "Needs attention" flags created and resolved;
- median time from flag creation to resolution.

Version 1 excludes predictive ETA, driver ranking, and customer satisfaction scoring. Those metrics risk implying precision that the current data cannot support.

Ben owns metric definitions and data validation. Noah owns event extraction. Priya owns report requirements. The report should display the date range and timezone used for aggregation.

A flag resolution time is measured from the first transition into "Needs attention" until the transition to "Resolved". Reopening a flag starts a new interval.
