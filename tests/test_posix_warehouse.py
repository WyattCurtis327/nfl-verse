from __future__ import annotations

from pathlib import Path

import pandas as pd

from analytics.dbt_run import setup_warehouse


def _write_parquet(path: Path, frame: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)


def test_schedules_view_from_posix_parquet(tmp_path: Path) -> None:
    _write_parquet(
        tmp_path / "schedules" / "games.parquet",
        pd.DataFrame(
            [
                {
                    "game_id": "2025_01_SF_SEA",
                    "season": 2025,
                    "week": 1,
                    "game_type": "REG",
                    "home_team": "SEA",
                    "away_team": "SF",
                    "home_score": 24,
                    "away_score": 17,
                    "gameday": "2025-09-07",
                }
            ]
        ),
    )
    db = tmp_path / "warehouse.duckdb"
    con = setup_warehouse(db, tmp_path)
    try:
        n = con.execute("SELECT COUNT(*) FROM dim_game").fetchone()[0]
        assert n == 1
        points = con.execute(
            "SELECT team, point_diff FROM fact_team_game ORDER BY team"
        ).fetchall()
        assert ("SEA", 7) in points
        assert ("SF", -7) in points
    finally:
        con.close()


def test_missing_parquet_drops_view(tmp_path: Path) -> None:
    db = tmp_path / "warehouse.duckdb"
    con = setup_warehouse(db, tmp_path)
    try:
        names = {
            row[0]
            for row in con.execute(
                "SELECT table_name FROM information_schema.tables"
            ).fetchall()
        }
        assert "dim_game" not in names
        assert "fact_play" not in names
        assert "fact_team_game" not in names
        assert "fact_pick" not in names
    finally:
        con.close()


def test_plays_uses_ensemble_threshold(tmp_path: Path) -> None:
    _write_parquet(
        tmp_path / "board" / "game_predictions.parquet",
        pd.DataFrame(
            [
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "2026-09-01T00:00:00",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "ensemble",
                    "spread_pick": "SEA",
                    "spread_confidence": 0.62,
                    "home_spread": -3.0,
                    "total_pick": "over",
                    "total_confidence": 0.40,
                    "total_line": 44.5,
                },
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "2026-09-01T00:00:00",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "elo",
                    "spread_pick": "SEA",
                    "spread_confidence": 0.70,
                    "home_spread": -3.0,
                    "total_pick": "under",
                    "total_confidence": 0.55,
                    "total_line": 44.5,
                },
            ]
        ),
    )
    db = tmp_path / "warehouse.duckdb"
    con = setup_warehouse(db, tmp_path)
    try:
        rows = con.execute(
            "SELECT market, pick, models_agree, n_base_models FROM fact_pick ORDER BY market"
        ).fetchall()
        assert rows == [("spread", "SEA", 1, 1)]
    finally:
        con.close()
