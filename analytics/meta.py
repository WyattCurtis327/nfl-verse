# analytics/meta.py
from __future__ import annotations

from typing import Any

import duckdb

from analytics.db import WAREHOUSE_VIEWS, view_exists
from predictions.simulation import infer_next_week


def stats_season(con: duckdb.DuckDBPyConnection) -> int | None:
    if not view_exists(con, "schedules"):
        return None
    row = con.execute(
        """
        SELECT MAX(season)
        FROM schedules
        WHERE home_score IS NOT NULL AND away_score IS NOT NULL
          AND game_type IN ('REG', 'WC', 'DIV', 'CON', 'SB')
        """
    ).fetchone()
    if not row or row[0] is None:
        return None
    return int(row[0])


def board_season_week(con: duckdb.DuckDBPyConnection) -> tuple[int | None, int | None]:
    if not view_exists(con, "schedules"):
        return None, None
    # Use execute + fetchall to avoid ResourceInUseException with .sql().df()
    sched = con.execute("SELECT DISTINCT season FROM schedules WHERE season IS NOT NULL ORDER BY season").fetchdf()
    if sched.empty or "season" not in sched.columns:
        return None, None
    season = int(sched["season"].max())
    # For week, use a lighter query or cached value
    week_row = con.execute("SELECT MAX(week) FROM schedules WHERE season = ?", [season]).fetchone()
    week = int(week_row[0]) if week_row and week_row[0] is not None else 1
    return season, week


def bookmakers(con: duckdb.DuckDBPyConnection) -> list[str]:
    if not view_exists(con, "live_odds"):
        return []
    frame = con.execute(
        "SELECT DISTINCT bookmaker FROM live_odds WHERE bookmaker IS NOT NULL ORDER BY 1"
    ).fetchdf()
    return [str(v) for v in frame["bookmaker"].tolist()]


def view_inventory(con: duckdb.DuckDBPyConnection) -> dict[str, int | None]:
    out: dict[str, int | None] = {}
    for name in WAREHOUSE_VIEWS:
        if not view_exists(con, name):
            out[name] = None
        else:
            count = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            out[name] = int(count) if count is not None else 0
    return out


def warehouse_meta(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    season, week = board_season_week(con)
    return {
        "stats_season": stats_season(con),
        "board_season": season,
        "board_week": week,
        "bookmakers": bookmakers(con),
        "views": view_inventory(con),
    }
