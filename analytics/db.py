from __future__ import annotations

from typing import Any

import duckdb
import pandas as pd

from analytics.dbt_run import GOLD_TABLES, apply_search_path
from common import DB_PATH

VIEW_REASONS: dict[str, str] = {
    "fact_play": "no_pbp",
    "dim_game": "no_schedules",
    "fact_team_game": "no_schedules",
    "fact_game_line": "no_live_odds",
    "fact_game_prediction": "no_predictions",
    "fact_prediction_grade": "no_grades",
}

WAREHOUSE_VIEWS: tuple[str, ...] = GOLD_TABLES


def connect_readonly() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    return apply_search_path(con)


def view_exists(con: duckdb.DuckDBPyConnection, name: str) -> bool:
    row = con.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?",
        [name],
    ).fetchone()
    return bool(row and row[0])


def missing_reason(con: duckdb.DuckDBPyConnection, *names: str) -> str | None:
    for name in names:
        if not view_exists(con, name):
            return VIEW_REASONS.get(name, f"no_{name}")
    return None


def rows_payload(frame: pd.DataFrame) -> list[dict[str, Any]]:
    if frame is None or frame.empty:
        return []
    clean = frame.astype(object).where(frame.notna(), None)
    return clean.to_dict(orient="records")


class QueryCache:
    def __init__(self) -> None:
        self._data: dict[tuple, Any] = {}

    def get(self, key: tuple) -> Any:
        return self._data.get(key)

    def set(self, key: tuple, value: Any) -> None:
        self._data[key] = value

    def clear(self) -> None:
        self._data.clear()
