# 0002. SUDM layers for the nfl-verse warehouse

Date: 2026-12-24

## Status

Accepted

## Context

The warehouse was a flat dbt project: `staging` copies of parquet, `stats` game-grain tables, and `marts` for dashboards. The API, prediction models, and Superset each read those tables — and often the raw play-by-play — so the same rules (scrimmage play, tackle vs assist, play-weighted rates) were written more than once.

The [SUDM Engineering Methodology Standard v0.3](file:///C:/Users/wyatt/OneDrive/Documents/SUDM%20Engineering%20Methodology%20Standard%20v0.3.md) is the working checklist. This repo is local DuckDB with public NFL data, not Prism on Databricks, so the standard is adapted.

## Decision

Layers, folders, and names follow SUDM. Data flows one way. The API and prediction models read Gold. Superset reads semantic views.

| Layer | Folder | Schema | Naming | May read |
|---|---|---|---|---|
| Landing | parquet under `data/landing/` (sources) | n/a | file names | n/a |
| Silver Source | `models/silver_src/` | `silver_src` | `slv_<source>_<table>` | sources and seeds only |
| Hubs | `models/silver_udm/hub/` | `silver_udm` | `slv_conf_<name>_hb` | `silver_src`, `silver_udm`, seeds |
| Spokes | `models/silver_udm/spoke/` | `silver_udm` | `slv[_conf]_<name>_sp` | `silver_src`, `silver_udm` |
| Gold | `models/gold/` | `gold` | `dim_`, `fact_` | `silver_udm` only |
| Semantic | `models/semantic/` plus MetricFlow on Gold | `semantic` | `sem_*` views; existing metric names | Gold only |

`generate_schema_name` writes the custom schema as-is (not `main_gold`). DuckDB connections set `search_path` to `semantic` first, then `gold`.

### Skipped from SUDM

These Prism rules do not apply here and are not implemented:

- CDC / SCD2 history and Change Data Feed
- SHA-256 hub keys (`_hkey`); natural keys are used (`team_key`, `player_id`, `game_id`)
- Column masking, ABAC, and personal-data classification
- Databricks catalog names and `exclude_from_prod`
- `9999-12-31` open-end dating (no versioned hubs)
- Linear tickets, FRDs, and dbt Cloud release jobs

### Deliberate behavior change

The EPA prediction model used to average every play and fill missing EPA with 0. It now uses `fact_play` rows where `is_scrimmage_play` is true, the same definition as team offense and defense. Other API and dashboard numbers stay the same.

### Mapping from the previous views

| Previous | SUDM object |
|---|---|
| `pbp` | `slv_nflverse_pbp` → `slv_nflverse_play_sp` → `fact_play` |
| `schedules` | `slv_nflverse_schedules` → `slv_conf_game_hb` → `dim_game` |
| `rosters` | `slv_nflverse_rosters` → `slv_conf_player_hb` → `dim_player`; season snapshots → `dim_player_season` |
| `team_offense` / `team_defense` / `team_score` | conformed team-game spokes → `fact_team_game` |
| `player_offense` / `player_defense` | conformed player-game spokes → `fact_player_game` |
| `explore_points` / `explore_net` | `fact_team_game` |
| `weekly_net` | `fact_team_week` |
| `team_season` | `fact_team_season` |
| `board_odds` | `fact_game_line` (`line_source = 'live'`) |
| `board_picks` | `fact_game_prediction` |
| `board_grades` | `fact_prediction_grade` |
| `plays` | `fact_pick` |
| `unit_flags` | `fact_unit_flag` |
| `metricflow_time_spine` | `slv_conf_ref_calendar_hb` → `dim_date` |

## Consequences

- Python API and prediction SQL that named `pbp` or `schedules` must use Gold tables.
- Superset datasets read `semantic.sem_*` views. Dataset metrics match MetricFlow names and SUM/SUM formulas.
- `sem_player_game.game_team` is the team at kickoff. `sem_player_game.current_team` is the latest roster team.
- Lineage and naming tests fail the build if a layer reads the wrong way.
- Historical team abbreviations (`OAK`, `STL`, `SD`, roster codes such as `ARZ` and `SL`) stay on the row as `team`; `team_key` is the current franchise code. Current codes (`LV`, `LA`, `LAC`) map to themselves.
