# Warehouse and API

Gold tables registered in `analytics.db.WAREHOUSE_VIEWS` (`dim_*`, `fact_*`). Semantic views (`sem_*`) wrap Gold for Superset. `GET /api/meta` reports each Gold table as a row count or `null` when the table is absent. Rebuild with `python -m weekly.setup_duckdb` (dbt). DuckDB sessions need `SET search_path = 'semantic,gold,silver_udm,silver_src,main'`.

Walk-forward output is parquet at `artifacts/walkforward/walkforward_2025.parquet`, not a view. Do not query it from the dashboard unless a view is added first.

| Page | Where | Grain | Filters |
| --- | --- | --- | --- | --- |
| Game roster form | Superset slug `game-roster-form` | `sem_game_roster_form` | season, week, game, inactive |
| Admin | Dashboard tab on `game-roster-form` | refresh page at `:8000` | source, rebuild, predict, grade |

The React routes below are retired. Superset is the dashboard.

| Page | Route | Query function | Filters |
| --- | --- | --- | --- |
| Explore | `GET /api/explore/points` | `team_points` | season, optional week |
| Explore | `GET /api/explore/offense` | `offense_epa` | season, optional week |
| Explore | `GET /api/explore/defense` | `defense_epa` | season, optional week |
| Explore | `GET /api/explore/net` | `net_unit` | season, optional week |
| Board | `GET /api/board/odds` | `live_odds_board` | season, week, bookmaker |
| Board | `GET /api/board/picks` | `latest_picks` | season, week |
| Board | `GET /api/board/grades` | `model_grades` | season, optional week |
| Recommendations | `GET /api/recommendations` | `build_recommendations` | season, week, optional threshold |
| SQL | `POST /api/sql` | `run_sql` | body `{query}` |

`net_unit` is not its own view. It joins offense EPA, defense EPA, and points in pandas. `net_epa` = `off_epa_per_play` − `def_epa_per_play`.

Explore chart fields: points `point_diff`, offense `off_epa_per_play`, defense `def_epa_per_play`, net `net_epa`. Category column is `team`.
