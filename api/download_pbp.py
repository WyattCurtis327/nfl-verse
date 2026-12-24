"""Download all nflverse play-by-play parquet files.

Source: https://github.com/nflverse/nflverse-data/releases/tag/pbp
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common import PBP_DIR

RELEASE_API = "https://api.github.com/repos/nflverse/nflverse-data/releases/tags/pbp"
USER_AGENT = "nfl-verse-analytics/1.0"
MAX_WORKERS = 6
RETRIES = 3
PBP_NAME = re.compile(r"play_by_play_(\d{4})\.parquet$")


def _request(url: str, dest: Path | None = None) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_error: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                if dest is None:
                    return resp.read()
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(dest.suffix + ".part")
                with tmp.open("wb") as f:
                    while True:
                        chunk = resp.read(1024 * 1024)
                        if not chunk:
                            break
                        f.write(chunk)
                tmp.replace(dest)
                return None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            print(f"  retry {attempt}/{RETRIES} {url}: {exc}")
    raise RuntimeError(f"failed after {RETRIES} attempts: {url}") from last_error


def list_parquet_assets() -> list[dict]:
    payload = json.loads(_request(RELEASE_API))
    assets = [
        {
            "name": a["name"],
            "size": a["size"],
            "url": a["browser_download_url"],
        }
        for a in payload["assets"]
        if a["name"].endswith(".parquet")
    ]
    assets.sort(key=lambda a: a["name"])
    return assets


def season_from_name(name: str) -> int | None:
    match = PBP_NAME.match(name)
    return int(match.group(1)) if match else None


def current_pbp_season(assets: list[dict]) -> int | None:
    years = [season_from_name(a["name"]) for a in assets]
    years = [y for y in years if y is not None]
    return max(years) if years else None


def download_one(
    asset: dict,
    *,
    current_season: int | None = None,
    force: bool = False,
) -> str:
    dest = PBP_DIR / asset["name"]
    season = season_from_name(asset["name"])
    if dest.exists() and not force:
        if season is not None and current_season is not None and season < current_season:
            return f"skip  {asset['name']}"
        if dest.stat().st_size == asset["size"]:
            return f"skip  {asset['name']}"
    _request(asset["url"], dest=dest)
    actual = dest.stat().st_size
    if actual != asset["size"]:
        dest.unlink(missing_ok=True)
        raise RuntimeError(
            f"size mismatch {asset['name']}: got {actual}, expected {asset['size']}"
        )
    return f"ok    {asset['name']}"


def download_pbp(*, force: bool = False) -> int:
    print("Listing nflverse pbp parquet assets...")
    assets = list_parquet_assets()
    if not assets:
        print("No parquet assets found on the pbp release.")
        return 1

    latest = current_pbp_season(assets)
    PBP_DIR.mkdir(parents=True, exist_ok=True)
    print(
        f"Found {len(assets)} files. "
        f"Past seasons stay on disk if present; current season is {latest}."
    )

    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {
            pool.submit(download_one, asset, current_season=latest, force=force): asset["name"]
            for asset in assets
        }
        for future in as_completed(futures):
            name = futures[future]
            try:
                print(future.result())
            except Exception as exc:  # noqa: BLE001
                msg = f"fail  {name}: {exc}"
                print(msg)
                errors.append(msg)

    if errors:
        print(f"\nFinished with {len(errors)} error(s).")
        return 1

    print(f"\nPBP parquet is in {PBP_DIR}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download every season, including files already on disk",
    )
    args = parser.parse_args()
    return download_pbp(force=args.force)


if __name__ == "__main__":
    sys.exit(main())
