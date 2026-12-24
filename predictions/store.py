"""Load local DuckDB/parquet frames and persist prediction outputs."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

from common import DATA_DIR, DB_PATH
from setup_duckdb import connect, setup

PREDICTIONS_DIR = DATA_DIR / "predictions"
PREDICTIONS_PATH = PREDICTIONS_DIR / "game_predictions.parquet"
GRADES_PATH = PREDICTIONS_DIR / "prediction_grades.parquet"
NFELO_RATINGS_PATH = DATA_DIR / "nfelo" / "nfelo_ratings.parquet"
NFELO_GAMES_PATH = DATA_DIR / "nfelo" / "nfelo_games.parquet"

SCHEDULE_MERGE_COLS = (
    "game_id",
    "div_game",
    "roof",
    "temp",
    "weekday",
    "gametime",
    "season",
    "week",
    "game_type",
    "gameday",
    "home_score",
    "away_score",
)


def load_table(con, name: str) -> pd.DataFrame:
    exists = con.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?",
        [name],
    ).fetchone()[0]
    if not exists:
        return pd.DataFrame()
    # Ensure any previous result is consumed (fixes ResourceInUseException)
    con.execute("SELECT 1").fetchall()
    return con.sql(f"SELECT * FROM {name}").df()


def load_parquet(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


def append_parquet(path: Path, frame: pd.DataFrame) -> pd.DataFrame:
    path.parent.mkdir(parents=True, exist_ok=True)
    if frame.empty:
        return load_parquet(path)
    existing = load_parquet(path)
    combined = pd.concat([existing, frame], ignore_index=True) if not existing.empty else frame
    combined.to_parquet(path, index=False)
    return combined


def save_prediction_csv(
    frame: pd.DataFrame,
    *,
    directory: Path | None = None,
    when: datetime | None = None,
) -> Path | None:
    if frame.empty:
        return None
    dest_dir = directory if directory is not None else PREDICTIONS_DIR
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = (when or datetime.now()).strftime("%Y%m%d_%H_%M_%S")
    dest = dest_dir / f"{stamp}.csv"
    frame.to_csv(dest, index=False)
    return dest


def refresh_prediction_views() -> None:
    con = setup()
    con.close()


def load_context() -> dict[str, pd.DataFrame]:
    if not DB_PATH.exists():
        raise FileNotFoundError("DuckDB database missing. Run python setup_duckdb.py first.")
    con = connect(read_only=True)
    try:
        return {
            "pbp": load_table(con, "pbp"),
            "schedules": load_table(con, "schedules"),
            "live_odds": load_table(con, "live_odds"),
            "closing_lines": load_table(con, "closing_lines"),
            "predictions": load_parquet(PREDICTIONS_PATH),
            "grades": load_parquet(GRADES_PATH),
            "nfelo_ratings": load_parquet(NFELO_RATINGS_PATH),
            "nfelo_games": load_parquet(NFELO_GAMES_PATH),
        }
    finally:
        con.close()


def merge_schedule_onto_odds(odds: pd.DataFrame, schedule: pd.DataFrame) -> pd.DataFrame:
    if odds.empty or schedule.empty or "game_id" not in odds.columns:
        return odds
    cols = [c for c in SCHEDULE_MERGE_COLS if c in schedule.columns]
    extra = [c for c in cols if c != "game_id" and c not in odds.columns]
    if not extra:
        return odds
    meta = schedule[["game_id", *extra]].drop_duplicates("game_id")
    return odds.merge(meta, on="game_id", how="left")
