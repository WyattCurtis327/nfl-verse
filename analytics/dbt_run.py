"""Run the nflverse dbt project against a DuckDB file and parquet directory."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import duckdb

from common import ROOT

BASE_VIEWS: tuple[str, ...] = (
    "pbp",
    "schedules",
    "rosters",
    "closing_lines",
    "live_odds",
    "live_lines",
    "nfelo_ratings",
    "nfelo_games",
    "game_predictions",
    "prediction_grades",
)

STAT_VIEWS: tuple[str, ...] = (
    "team_offense",
    "team_defense",
    "player_offense",
    "player_defense",
    "team_score",
)

DASHBOARD_VIEWS: tuple[str, ...] = (
    "explore_points",
    "explore_net",
    "weekly_net",
    "team_season",
    "board_odds",
    "board_picks",
    "board_grades",
    "plays",
    "unit_flags",
)

SEMANTIC_VIEWS: tuple[str, ...] = (
    "team_game",
    "player_offense_stats",
    "player_defense_stats",
)

TIME_SPINE = "metricflow_time_spine"

SOURCE_FLAGS: tuple[tuple[str, str, bool], ...] = (
    ("has_pbp", "pbp/play_by_play_*.parquet", True),
    ("has_schedules", "schedules/games.parquet", False),
    ("has_rosters", "rosters/roster_*.parquet", True),
    ("has_closing_lines", "odds/closing_lines.parquet", False),
    ("has_live_odds", "odds/live_odds.parquet", False),
    ("has_live_lines", "odds/live_lines.parquet", False),
    ("has_nfelo_ratings", "nfelo/nfelo_ratings.parquet", False),
    ("has_nfelo_games", "nfelo/nfelo_games.parquet", False),
    ("has_game_predictions", "predictions/game_predictions.parquet", False),
    ("has_prediction_grades", "predictions/prediction_grades.parquet", False),
)


def detect_source_flags(data_dir: Path) -> dict[str, bool]:
    data_dir = Path(data_dir)
    flags: dict[str, bool] = {}
    for name, relpath, globbed in SOURCE_FLAGS:
        path = data_dir / relpath
        if globbed:
            flags[name] = any(path.parent.glob(path.name))
        else:
            flags[name] = path.exists()
    return flags


def dbt_vars(data_dir: Path) -> dict[str, object]:
    return {"data_dir": Path(data_dir).as_posix(), **detect_source_flags(data_dir)}


def _drop_stale_relations(db_path: Path) -> None:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    try:
        for name in (*BASE_VIEWS, *STAT_VIEWS, *DASHBOARD_VIEWS, TIME_SPINE):
            con.execute(f"DROP VIEW IF EXISTS {name}")
            con.execute(f"DROP TABLE IF EXISTS {name}")
        for name in SEMANTIC_VIEWS:
            try:
                con.execute(f"DROP SEMANTIC VIEW IF EXISTS {name}")
            except duckdb.Error:
                pass
    finally:
        con.close()


def run_dbt(
    db_path: Path,
    data_dir: Path,
    *,
    target: str = "host",
    select: str = "path:models",
    command: str = "build",
    extra_vars: dict[str, object] | None = None,
) -> None:
    db_path = Path(db_path)
    data_dir = Path(data_dir)
    if command != "parse":
        _drop_stale_relations(db_path)
    env = os.environ.copy()
    env["DBT_PROFILES_DIR"] = str(ROOT)
    env["NFLVERSE_DUCKDB_PATH"] = str(db_path)
    vars_payload = dbt_vars(data_dir)
    if extra_vars:
        vars_payload.update(extra_vars)
    dbt_bin = Path(sys.executable).with_name("dbt.exe" if os.name == "nt" else "dbt")
    cmd = [
        str(dbt_bin),
        command,
        "--project-dir",
        str(ROOT),
        "--profiles-dir",
        str(ROOT),
        "--target",
        target,
        "--vars",
        json.dumps(vars_payload),
        "--quiet",
        "--warn-error-options",
        '{"error": ["NoNodesForSelectionCriteria"]}',
    ]
    if command != "parse":
        cmd.extend(["--select", select])
    subprocess.run(cmd, check=True, env=env, cwd=str(ROOT), text=True)


def setup_warehouse(
    db_path: Path,
    data_dir: Path,
    *,
    target: str = "host",
) -> duckdb.DuckDBPyConnection:
    run_dbt(db_path, data_dir, target=target)
    return duckdb.connect(str(db_path))
