"""Download nflverse season roster parquet files, with refresh support."""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common import ROSTER_PARQUET_URL, ROSTERS_DIR, ROSTERS_RELEASE_API, download_file, request_json

DEFAULT_START_SEASON = 1999


def available_roster_seasons() -> list[int]:
    payload, _headers = request_json(ROSTERS_RELEASE_API)
    years = {
        int(match.group(1))
        for asset in payload["assets"]
        if (match := re.match(r"roster_(\d{4})\.parquet$", asset["name"]))
    }
    return sorted(years)


def download_rosters(
    *,
    start: int = DEFAULT_START_SEASON,
    end: int | None = None,
    force: bool = False,
    current_only: bool = False,
) -> None:
    seasons = available_roster_seasons()
    if not seasons:
        raise RuntimeError("No roster parquet files found on the nflverse release.")

    latest = seasons[-1]
    end_year = end or latest
    if current_only:
        wanted = [year for year in (latest - 1, latest) if year in seasons]
    else:
        wanted = [year for year in seasons if start <= year <= end_year]

    ROSTERS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Rosters: {len(wanted)} seasons ({wanted[0]}-{wanted[-1]})")

    today_year = date.today().year
    for season in wanted:
        dest = ROSTERS_DIR / f"roster_{season}.parquet"
        stale_enough_to_skip = dest.exists() and season < today_year - 1 and not force
        if stale_enough_to_skip:
            print(f"skip  roster_{season}.parquet")
            continue
        url = ROSTER_PARQUET_URL.format(season=season)
        print(f"ok    roster_{season}.parquet")
        download_file(url, dest)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int, default=DEFAULT_START_SEASON)
    parser.add_argument("--end", type=int, default=None)
    parser.add_argument("--force", action="store_true", help="Re-download even older seasons")
    parser.add_argument(
        "--current",
        action="store_true",
        help="Only refresh this season and last season",
    )
    args = parser.parse_args()
    download_rosters(start=args.start, end=args.end, force=args.force, current_only=args.current)
    return 0


if __name__ == "__main__":
    sys.exit(main())
