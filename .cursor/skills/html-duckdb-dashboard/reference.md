# Warehouse and API

Views registered in `analytics.db.WAREHOUSE_VIEWS`: `pbp`, `schedules`, `rosters`, `closing_lines`, `live_odds`, `live_lines`, `nfelo_ratings`, `nfelo_games`, `game_predictions`, `prediction_grades`. `GET /api/meta` reports each as a row count or `null` when the view is absent. Rebuild with `python setup_duckdb.py` (dbt).

Walk-forward output is parquet at `data/predictions/walkforward_2025.parquet`, not a view. Do not query it from the dashboard unless a view is added first.

| Page | Where | Grain | Filters |
| --- | --- | --- | --- | --- |
| NFL team dashboard | Superset slug `nfl-teams` | `team_season`, `weekly_net` | season |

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
