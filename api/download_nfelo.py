"""Download nfelo team ratings and per-game lines (no Databricks)."""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common import DATA_DIR
from predictions.nfelo import fetch_nfelo_games, fetch_nfelo_snapshot

NFELO_DIR = DATA_DIR / "nfelo"


def download_nfelo() -> None:
    NFELO_DIR.mkdir(parents=True, exist_ok=True)
    ratings = fetch_nfelo_snapshot()
    ratings_path = NFELO_DIR / "nfelo_ratings.parquet"
    ratings.to_parquet(ratings_path, index=False)
    print(f"nfelo ratings: {len(ratings):,} rows -> {ratings_path}")

    games = fetch_nfelo_games()
    if "game_id" in games.columns and "season" not in games.columns:
        games["season"] = games["game_id"].astype(str).str.extract(r"^(\d{4})_")[0].astype("Int64")
    games_path = NFELO_DIR / "nfelo_games.parquet"
    games.to_parquet(games_path, index=False)
    print(f"nfelo games:   {len(games):,} rows -> {games_path}")


def main() -> int:
    download_nfelo()
    return 0


if __name__ == "__main__":
    sys.exit(main())
