from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from analytics.dbt_run import setup_warehouse


def register_table(con: duckdb.DuckDBPyConnection, name: str, frame: pd.DataFrame) -> None:
    con.register("_tmp", frame)
    con.execute(f"CREATE TABLE {name} AS SELECT * FROM _tmp")
    con.unregister("_tmp")


def write_parquet(path: Path, frame: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)


def build_from_frames(
    tmp_path: Path,
    *,
    pbp: pd.DataFrame | None = None,
    schedules: pd.DataFrame | None = None,
    rosters: pd.DataFrame | None = None,
    game_predictions: pd.DataFrame | None = None,
) -> duckdb.DuckDBPyConnection:
    if pbp is not None:
        write_parquet(tmp_path / "pbp" / "play_by_play_2025.parquet", pbp)
    if schedules is not None:
        write_parquet(tmp_path / "schedules" / "games.parquet", schedules)
    if rosters is not None:
        write_parquet(tmp_path / "rosters" / "roster_2025.parquet", rosters)
    if game_predictions is not None:
        write_parquet(tmp_path / "predictions" / "game_predictions.parquet", game_predictions)
    return setup_warehouse(tmp_path / "warehouse.duckdb", tmp_path)
