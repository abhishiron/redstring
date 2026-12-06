---
title: Metrics definitions and May baseline
date: 2026-05-05
source: analytics specification
---
# Metrics

Ben published the following definitions for the pilot dashboard.

**Status coverage:** deliveries with at least one driver-submitted status update divided by all imported deliveries. Excludes cancelled test records.

**Stale rate:** deliveries whose latest status is older than five minutes divided by deliveries with at least one status update. This is not the same as status coverage.

**Coordination time:** dispatcher-reported minutes spent coordinating delivery exceptions per shift. The measure is self-reported and should be compared only across equivalent shifts.

May baseline collected from four dispatchers over ten comparable shifts:
- average coordination time: 96 minutes per shift;
- status coverage: 74%;
- stale rate: 18%.

Do not compare the stale rate directly with the percentage of all deliveries lacking a status. They have different denominators.
