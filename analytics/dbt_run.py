"""Run the nflverse dbt project against a DuckDB file and parquet directory."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import duckdb

from common import ROOT

GOLD_TABLES: tuple[str, ...] = (
    "dim_team",
    "dim_player",
    "dim_player_season",
    "dim_game",
    "dim_date",
    "fact_play",
    "fact_game_result",
    "fact_team_game",
    "fact_player_game",
    "fact_team_season",
    "fact_team_week",
    "fact_team_game_net",
    "fact_game_line",
    "fact_game_line_long",
    "fact_game_prediction",
    "fact_prediction_grade",
    "fact_nfelo_rating",
    "fact_nfelo_game",
    "fact_pick",
    "fact_unit_flag",
    "fact_game_roster_form",
)

SEMANTIC_VIEWS: tuple[str, ...] = (
    "sem_team",
    "sem_date",
    "sem_player",
    "sem_player_season",
    "sem_game",
    "sem_game_result",
    "sem_team_game",
    "sem_player_game",
    "sem_team_season",
    "sem_team_week",
    "sem_team_game_net",
    "sem_game_line",
    "sem_game_line_long",
    "sem_game_prediction",
    "sem_prediction_grade",
    "sem_nfelo_rating",
    "sem_nfelo_game",
    "sem_pick",
    "sem_unit_flag",
    "sem_game_roster_form",
)

SUDM_SCHEMAS: tuple[str, ...] = ("semantic", "gold", "silver", "bronze", "main")
LEGACY_SCHEMAS: tuple[str, ...] = ("silver_udm", "silver_src")
SEARCH_PATH = "semantic,gold,silver,bronze,main"

SOURCE_FLAGS: tuple[tuple[str, str, bool], ...] = (
    ("has_pbp", "pbp/play_by_play_*.parquet", True),
    ("has_schedules", "schedules/games.parquet", False),
    ("has_rosters", "rosters/roster_*.parquet", True),
    ("has_closing_lines", "odds/closing_lines.parquet", False),
    ("has_live_odds", "odds/live_odds.parquet", False),
    ("has_live_lines", "odds/live_lines.parquet", False),
    ("has_nfelo_ratings", "nfelo/nfelo_ratings.parquet", False),
    ("has_nfelo_games", "nfelo/nfelo_games.parquet", False),
    ("has_game_predictions", "board/game_predictions.parquet", False),
    ("has_prediction_grades", "board/prediction_grades.parquet", False),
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


def apply_search_path(con: duckdb.DuckDBPyConnection) -> duckdb.DuckDBPyConnection:
    con.execute(f"SET search_path = '{SEARCH_PATH}'")
    return con


def _drop_stale_relations(db_path: Path) -> None:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    try:
        for schema in SUDM_SCHEMAS:
            con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        schemas = SUDM_SCHEMAS + LEGACY_SCHEMAS
        placeholders = ", ".join("?" for _ in schemas)
        rows = con.execute(
            f"""
            SELECT table_schema, table_name, table_type
            FROM information_schema.tables
            WHERE table_schema IN ({placeholders})
            """,
            list(schemas),
        ).fetchall()
        for schema, name, typ in rows:
            qualified = f'"{schema}"."{name}"'
            kind = (typ or "").upper()
            if "VIEW" in kind:
                con.execute(f"DROP VIEW IF EXISTS {qualified} CASCADE")
            else:
                con.execute(f"DROP TABLE IF EXISTS {qualified} CASCADE")
        for schema in LEGACY_SCHEMAS:
            con.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
    finally:
        con.close()


def run_dbt(
    db_path: Path,
    data_dir: Path,
    *,
    target: str = "host",
    select: str = "path:models path:seeds",
    command: str = "build",
    extra_vars: dict[str, object] | None = None,
) -> None:
    db_path = Path(db_path)
    data_dir = Path(data_dir)
    if command != "parse":
        _drop_stale_relations(db_path)
    env = os.environ.copy()
    env["DBT_PROFILES_DIR"] = str(ROOT)
    # Host profile reads NFLVERSE_DUCKDB_PATH. Container profile reads
    # SUPERSET_DUCKDB. Set both so `db_path` is the file dbt opens.
    env["NFLVERSE_DUCKDB_PATH"] = str(db_path)
    env["SUPERSET_DUCKDB"] = str(db_path)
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


def publish_built_database(build_path: Path, live_path: Path) -> None:
    """Replace the live DuckDB file with a finished build.

    dbt holds a write lock for the whole build. Building straight into the
    file Superset has open makes chart queries fail with
    "Conflicting lock is held in PID 0" because the builder is in another
    container. Publish only after the build connection is closed.
    """
    build_path = Path(build_path)
    live_path = Path(live_path)
    wal = Path(str(build_path) + ".wal")
    if wal.exists():
        raise RuntimeError(f"warehouse build left a write-ahead log at {wal}")
    live_path.parent.mkdir(parents=True, exist_ok=True)
    os.replace(build_path, live_path)


def setup_warehouse(
    db_path: Path,
    data_dir: Path,
    *,
    target: str = "host",
) -> duckdb.DuckDBPyConnection:
    run_dbt(db_path, data_dir, target=target)
    con = duckdb.connect(str(db_path))
    return apply_search_path(con)
