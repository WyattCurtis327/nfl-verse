# 0001. Apache Superset replaces the React analytics UI

Date: 2026-11-20

## Status

Accepted

## Context

The warehouse is parquet under `data/landing/` queried through DuckDB. A FastAPI + React app in `web/` was the analytics UI. We want Apache Superset for charts, SQL Lab, and dashboards, and we want a browser button to refresh the warehouse.

DuckDB views on the host bake Windows paths. A Linux container cannot open `data/warehouse/nflverse.duckdb`. Docker bind-mounts of a live DuckDB file also fight the single-writer lock used by `weekly.setup_duckdb`.

## Decision

- Analytics UI is local Apache Superset (Docker Compose, bind 127.0.0.1:8088).
- Superset reads parquet via a container-local DuckDB whose views use POSIX paths under `/warehouse`.
- Host `data/warehouse/nflverse.duckdb` stays for the notebook and `python -m weekly.setup_duckdb`.
- FastAPI at 127.0.0.1:8000 is the Refresh data page (Update / Predict / Grade / Rebuild views). It no longer serves Explore / Board / SQL JSON or `web/dist`.
- After a successful pipeline job, FastAPI best-effort rebuilds container views and flushes Redis cache.
- The grok.com NFL Team Performance automation is unchanged.

## Consequences

- Docker Desktop is required to open dashboards.
- Two DuckDB catalogs (host vs container) share parquet and the same dbt project, with different `data_dir` and DuckDB paths.
- Chart SQL must use aggregated views, not raw `pbp` scans.
- React in `web/` is retired.
