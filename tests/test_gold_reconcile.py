from pathlib import Path

import duckdb

from analytics.dbt_run import apply_search_path, run_dbt
from tests.test_semantic_views import _pbp, _rosters, _schedules
from tests.warehouse import write_parquet


def test_gold_play_and_game_counts_match_silver_source(tmp_path: Path) -> None:
    write_parquet(tmp_path / "pbp" / "play_by_play_2025.parquet", _pbp())
    write_parquet(tmp_path / "schedules" / "games.parquet", _schedules())
    write_parquet(tmp_path / "rosters" / "roster_2025.parquet", _rosters())
    db_path = tmp_path / "warehouse.duckdb"
    run_dbt(
        db_path,
        tmp_path,
        select="path:models path:seeds path:dbt_tests",
    )
    con = apply_search_path(duckdb.connect(str(db_path)))
    try:
        plays = con.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM gold.fact_play) AS gold_plays,
                (SELECT COUNT(*) FROM silver_src.slv_nflverse_pbp) AS silver_plays
            """
        ).fetchone()
        assert plays[0] == plays[1]
        assert plays[0] == len(_pbp())

        games = con.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM gold.dim_game) AS gold_games,
                (SELECT COUNT(*) FROM silver_src.slv_nflverse_schedules) AS silver_games
            """
        ).fetchone()
        assert games[0] == games[1]
        assert games[0] == len(_schedules())

        scored = con.execute(
            """
            SELECT COUNT(*)
            FROM gold.fact_team_game
            WHERE game_type = 'REG' AND team = 'SEA'
            """
        ).fetchone()[0]
        assert scored == 1
    finally:
        con.close()
