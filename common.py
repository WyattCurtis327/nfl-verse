"""Shared paths, env loading, HTTP helpers, and team-name mapping."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
PBP_DIR = DATA_DIR / "pbp"
SCHEDULES_DIR = DATA_DIR / "schedules"
ROSTERS_DIR = DATA_DIR / "rosters"
ODDS_DIR = DATA_DIR / "odds"
DB_PATH = DATA_DIR / "nflverse.duckdb"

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
    "San Diego Chargers": "LAC",
    "St. Louis Rams": "LA",
}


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
    upper = team_name.upper().strip()
    if upper in set(TEAM_NAME_TO_ABBR.values()):
        return upper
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
