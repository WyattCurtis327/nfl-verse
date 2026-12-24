"""Download the latest nflverse schedule parquet (all seasons)."""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common import SCHEDULES_DIR, SCHEDULES_PARQUET_URL, download_file


def download_schedules() -> None:
    dest = SCHEDULES_DIR / "games.parquet"
    print(f"Downloading schedules -> {dest}")
    download_file(SCHEDULES_PARQUET_URL, dest)
    print(f"Saved {dest.stat().st_size / 1024:.1f} KB")


def main() -> int:
    download_schedules()
    return 0


if __name__ == "__main__":
    sys.exit(main())
