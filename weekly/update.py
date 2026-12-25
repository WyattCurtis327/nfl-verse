"""Refresh schedules, rosters, live odds, and rebuild DuckDB views."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from api.download_nfelo import download_nfelo
from api.download_odds import download_odds
from api.download_pbp import download_pbp
from api.download_rosters import download_rosters
from api.download_schedules import download_schedules
from weekly.setup_duckdb import setup, smoke_test


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schedules", action="store_true")
    parser.add_argument("--rosters", action="store_true")
    parser.add_argument("--odds", action="store_true")
    parser.add_argument("--nfelo", action="store_true")
    parser.add_argument("--pbp", action="store_true")
    parser.add_argument("--force-rosters", action="store_true")
    parser.add_argument(
        "--force-pbp",
        action="store_true",
        help="Re-download every PBP season, including files already on disk",
    )
    parser.add_argument("--no-preseason", action="store_true")
    args = parser.parse_args()

    selected = args.schedules or args.rosters or args.odds or args.nfelo or args.pbp
    do_schedules = args.schedules or not selected
    do_rosters = args.rosters or not selected
    do_odds = args.odds or not selected
    do_nfelo = args.nfelo or not selected
    do_pbp = args.pbp or not selected

    if do_pbp:
        print("=== pbp ===")
        try:
            download_pbp(force=args.force_pbp)
        except Exception as exc:  # noqa: BLE001
            print(f"pbp download skipped: {exc}")
    if do_schedules:
        print("=== schedules ===")
        download_schedules()
    if do_rosters:
        print("=== rosters ===")
        download_rosters(force=args.force_rosters)
    if do_odds:
        print("=== odds ===")
        download_odds(include_preseason=not args.no_preseason)
    if do_nfelo:
        print("=== nfelo ===")
        try:
            download_nfelo()
        except Exception as exc:  # noqa: BLE001
            print(f"nfelo download skipped: {exc}")

    print("=== duckdb ===")
    con = setup()
    try:
        smoke_test(con)
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
