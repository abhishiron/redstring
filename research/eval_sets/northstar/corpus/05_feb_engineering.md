---
title: Engineering architecture note
date: 2026-02-18
source: engineering design
---
# RouteBoard architecture

The MVP uses a modular monolith:
- FastAPI service for API endpoints;
- PostgreSQL for operational data;
- Redis for short-lived caching and job coordination;
- React frontend;
- background worker for CSV validation and imports.

The team rejected microservices for the MVP because the team is small and deployment complexity would slow iteration.

The delivery record has an internal UUID, customer reference, route ID, driver ID, planned delivery window, latest status, status timestamp, and exception reason. Driver personal phone numbers are not stored in the development environment.

The first import path accepts CSV files with required columns: `customer_reference`, `route_code`, `planned_window_start`, `planned_window_end`, and `driver_code`. Invalid rows are returned in an error report; valid rows can still be imported.

Omar owns architecture. Noah owns backend implementation. Aisha owns the dispatcher UI. Ravi owns test strategy.
