"""Shared paths, env loading, HTTP helpers, and team-name mapping."""

from __future__ import annotations

import csv
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
LANDING_DIR = DATA_DIR / "landing"
WAREHOUSE_DIR = DATA_DIR / "warehouse"
JOB_DIR = DATA_DIR / "jobs"
ARTIFACTS_DIR = ROOT / "artifacts"
RUNS_DIR = ARTIFACTS_DIR / "runs"
WALKFORWARD_DIR = ARTIFACTS_DIR / "walkforward"
FANTASY_ARTIFACTS_DIR = ARTIFACTS_DIR / "fantasy"
FANTASY_SETTINGS_DIR = ROOT / "fantasy" / "settings"
PBP_DIR = LANDING_DIR / "pbp"
SCHEDULES_DIR = LANDING_DIR / "schedules"
ROSTERS_DIR = LANDING_DIR / "rosters"
ODDS_DIR = LANDING_DIR / "odds"
NFELO_DIR = LANDING_DIR / "nfelo"
BOARD_DIR = LANDING_DIR / "board"
DB_PATH = WAREHOUSE_DIR / "nflverse.duckdb"

USER_AGENT = "nfl-verse-analytics/1.0"
RETRIES = 3

NFL_PREDICTIONS_ENV = Path.home() / "nfl_predictions" / ".env"
SCHEDULES_PARQUET_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/schedules/games.parquet"
)
ROSTERS_RELEASE_API = (
    "https://api.github.com/repos/nflverse/nflverse-data/releases/tags/rosters"
)
ROSTER_PARQUET_URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/rosters/roster_{season}.parquet"
)
ODDS_API_BASE = "https://api.the-odds-api.com/v4"
DEFAULT_MARKETS = "h2h,spreads,totals"
DEFAULT_REGIONS = "us"

TEAM_NAME_TO_ABBR: dict[str, str] = {
    "Arizona Cardinals": "ARI",
    "Atlanta Falcons": "ATL",
    "Baltimore Ravens": "BAL",
    "Buffalo Bills": "BUF",
    "Carolina Panthers": "CAR",
    "Chicago Bears": "CHI",
    "Cincinnati Bengals": "CIN",
    "Cleveland Browns": "CLE",
    "Dallas Cowboys": "DAL",
    "Denver Broncos": "DEN",
    "Detroit Lions": "DET",
    "Green Bay Packers": "GB",
    "Houston Texans": "HOU",
    "Indianapolis Colts": "IND",
    "Jacksonville Jaguars": "JAX",
    "Kansas City Chiefs": "KC",
    "Las Vegas Raiders": "LV",
    "Los Angeles Chargers": "LAC",
    "Los Angeles Rams": "LA",
    "Miami Dolphins": "MIA",
    "Minnesota Vikings": "MIN",
    "New England Patriots": "NE",
    "New Orleans Saints": "NO",
    "New York Giants": "NYG",
    "New York Jets": "NYJ",
    "Philadelphia Eagles": "PHI",
    "Pittsburgh Steelers": "PIT",
    "San Francisco 49ers": "SF",
    "Seattle Seahawks": "SEA",
    "Tampa Bay Buccaneers": "TB",
    "Tennessee Titans": "TEN",
    "Washington Commanders": "WAS",
    "Washington Football Team": "WAS",
    "Washington Redskins": "WAS",
    "Oakland Raiders": "LV",
    "Los Angeles Raiders": "LV",
    "San Diego Chargers": "LAC",
    "St. Louis Rams": "LA",
    "Phoenix Cardinals": "ARI",
    "St. Louis Cardinals": "ARI",
}


@lru_cache(maxsize=1)
def team_source_to_key() -> dict[str, str]:
    """Legacy and current source abbreviations mapped onto the current franchise key."""
    path = ROOT / "seeds" / "silver_udm" / "slv_seed_ref_team_map.csv"
    mapping: dict[str, str] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            source = (row.get("source_team") or "").strip().upper()
            key = (row.get("team_key") or "").strip().upper()
            if source and key:
                mapping[source] = key
    return mapping


def current_team_key(team: str | None) -> str | None:
    if not team:
        return None
    code = str(team).strip().upper()
    if not code:
        return None
    return team_source_to_key().get(code, code)


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and value and key not in os.environ:
            os.environ[key] = value


def load_project_env() -> None:
    load_dotenv(ROOT / ".env")
    load_dotenv(NFL_PREDICTIONS_ENV)


def odds_api_key() -> str:
    load_project_env()
    return (
        os.environ.get("ODDS_API_KEY")
        or os.environ.get("odds_api_key")
        or ""
    ).strip()


def to_abbr(team_name: str) -> str | None:
    if not team_name:
        return None
    if team_name in TEAM_NAME_TO_ABBR:
        return TEAM_NAME_TO_ABBR[team_name]
    mapped = current_team_key(team_name)
    if mapped and mapped in set(TEAM_NAME_TO_ABBR.values()):
        return mapped
    return None


def request_bytes(url: str, *, params: dict[str, str] | None = None) -> tuple[bytes, dict[str, str]]:
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_error: Exception | None = None
    for _attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                headers = {k.lower(): v for k, v in resp.headers.items()}
                return resp.read(), headers
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
    raise RuntimeError(f"failed after {RETRIES} attempts: {url.split('?', 1)[0]}") from last_error


def request_json(url: str, *, params: dict[str, str] | None = None):
    payload, headers = request_bytes(url, params=params)
    return json.loads(payload.decode("utf-8")), headers


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    data, _headers = request_bytes(url)
    tmp.write_bytes(data)
    tmp.replace(dest)
