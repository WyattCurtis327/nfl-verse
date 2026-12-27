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
6. Roster tables on `game-roster-form` read `sem_game_roster_form` only. Do not compute the last-12 window in chart SQL. Other tabs on that dashboard read their own `sem_*` datasets.

## The game roster form dashboard

Slug `game-roster-form`. One dashboard, five tabs: League efficiency, Game roster form, Player efficiency, Plays and grades, Admin. Season filter defaults to the latest `sem_game_roster_form.season` when the container database is present. `label_colors` uses the 32 NFL primary hex colors.

1. On Game roster form, the user selects season, week, and game (away at home). Week does not filter the league heatmap or the player scatters.
2. Every game in a season uses that season's roster file. Kickoff roster is `roster_{season}.parquet`.
3. Each rostered player's stats are that player's own previous 12 appearances with `metric_date` strictly before kickoff.
4. Inactive means season-roster `status = 'INA'` only. The Inactive filter defaults to hidden and is clearable. It applies only to the roster tables.
5. Roster layout: matchup banner, then away offense, home offense, away defense, home defense. Offense positions are `QB`, `RB`, `FB`, `WR`, `TE`, `OL`, `T`, `G`, `C`, `OT`, `OG`, `K`, `P`, `LS`. Every other position is defense.
6. The **Admin** tab embeds http://127.0.0.1:8000/?embed=1 so landing sources can be refreshed from the dashboard.

## Check

`pytest tests/test_seed_dashboards.py tests/test_posix_warehouse.py`

Rebuild so the container picks up the seed: `docker compose -f superset/docker-compose.yml up -d --build`, then recreate `superset-init`. Open http://127.0.0.1:8088/superset/dashboard/game-roster-form/

View list: [reference.md](reference.md).
