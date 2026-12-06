---
title: August data quality review
date: 2026-08-11
source: analytics review
---
# Data quality review

Ben reviewed six weeks of RouteBoard event data.

Findings:
- Status coverage improved from the May baseline of 74% to 82% in the latest comparable period.
- Stale rate fell from 18% to 12%.
- Average coordination time fell from 96 to 83 minutes per comparable shift, but only six August shifts had complete time logs.
- 9% of driver status events arrived more than ten minutes after the event timestamp, usually due to delayed connectivity.

Interpretation:
The direction is encouraging, but the coordination-time sample is too small to support a strong causal claim. Status coverage and stale rate are more reliable at this stage.

Ben recommends labelling delayed-arrival events separately from genuinely old statuses. A late-arriving event should not automatically be interpreted as a driver failing to update.
