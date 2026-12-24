from __future__ import annotations

from typing import Any

import duckdb
import pandas as pd

from common import DB_PATH

VIEW_REASONS: dict[str, str] = {
    "pbp": "no_pbp",
    "schedules": "no_schedules",
    "live_odds": "no_live_odds",
    "game_predictions": "no_predictions",
    "prediction_grades": "no_grades",
}

WAREHOUSE_VIEWS: tuple[str, ...] = (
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


def connect_readonly() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(DB_PATH), read_only=True)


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
