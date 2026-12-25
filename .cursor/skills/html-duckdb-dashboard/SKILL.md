---
name: html-duckdb-dashboard
description: >-
  Build or extend the nfl-verse dashboard in Apache Superset against the local
  DuckDB warehouse. Use when adding a dashboard, chart, or warehouse view for
  NFL visuals. The browser never opens DuckDB. Do not use Shiny, Streamlit, or
  Databricks.
---

# Superset dashboard on DuckDB

The dashboard is Apache Superset at http://127.0.0.1:8088. Charts are seeded by `superset/seed_dashboards.py`. DuckDB stays in the container catalog built by the dbt project (`python -m weekly.setup_duckdb` / `superset/warehouse.py`). Leave `dashboard.py` and the Streamlit launcher in `ui.py` alone.

## Connection

- Container file: `/app/superset_home/nflverse.duckdb`, read-only from Superset.
- Views: dbt-duckdb models. Paths are POSIX parquet paths under `/warehouse` (the host `data/landing/` mount).
- Do not point Superset at the host `data/warehouse/nflverse.duckdb`. That file bakes Windows paths and is the pipeline's writer.
- Refresh the warehouse from http://127.0.0.1:8000. A successful job rebuilds the container views.

## Query boundary

1. Add a Gold dbt model under `models/gold/` for any new grain, then a `sem_*` view under `models/semantic/` that reads that Gold model.
2. Chart SQL reads `semantic.sem_*`, not Gold, Silver, or parquet.
3. Season rates are play-weighted dataset metrics: `SUM(epa) / SUM(off_epa_plays)`, not an average of per-game rates. Keep those metrics in `analytics/semantic_metrics.py` in tandem with MetricFlow.
4. Register the `sem_*` name in `DATASETS` in `superset/seed_dashboards.py` and add slices with `chart_form_data`. Use saved metric names, not AVG of a rate column.
5. Put the slices on a v2 layout with `dashboard_rows`. Widths in a row sum to 12.
6. Player charts can group by `game_team` (team at kickoff) or `current_team` (latest roster).

## The NFL team dashboard

Slug `nfl-teams`. Season filter defaults to the latest `sem_team_season.season` when the container database is present.

1. Scoring margin (points for minus points against).
2. Offensive EPA per play. Higher is better.
3. Defensive EPA per play. Lower is better.
4. Pass EPA and rush EPA on one bar chart.
5. Weekly net EPA heatmap, then the same series as a line.
6. Season stat line: record, points, EPA, success rate, yards per play, takeaways.

## Check

`pytest tests/test_seed_dashboards.py tests/test_posix_warehouse.py`

Rebuild so the container picks up the seed: `docker compose -f superset/docker-compose.yml up -d --build`, then recreate `superset-init`. Open http://127.0.0.1:8088/superset/dashboard/nfl-teams/

View list: [reference.md](reference.md).
