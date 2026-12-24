"""Download live NFL spreads, totals, and moneylines from The Odds API."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.download_schedules import download_schedules
from common import (
    DEFAULT_MARKETS,
    DEFAULT_REGIONS,
    ODDS_API_BASE,
    ODDS_DIR,
    SCHEDULES_DIR,
    odds_api_key,
    request_json,
    to_abbr,
)

ET = ZoneInfo("America/New_York")
SPORTS = ("americanfootball_nfl", "americanfootball_nfl_preseason")


def kickoff_et_date(commence_time: str) -> str:
    kickoff = datetime.fromisoformat(commence_time.replace("Z", "+00:00"))
    return kickoff.astimezone(ET).date().isoformat()


def load_schedule() -> pd.DataFrame:
    path = SCHEDULES_DIR / "games.parquet"
    if not path.exists():
        download_schedules()
    return pd.read_parquet(path)


def fetch_sport_odds(sport: str, api_key: str, regions: str, markets: str) -> tuple[list[dict], dict[str, str]]:
    url = f"{ODDS_API_BASE}/sports/{sport}/odds"
    payload, headers = request_json(
        url,
        params={
            "apiKey": api_key,
            "regions": regions,
            "markets": markets,
            "oddsFormat": "american",
        },
    )
    usage = {
        "x-requests-remaining": headers.get("x-requests-remaining", ""),
        "x-requests-used": headers.get("x-requests-used", ""),
        "x-requests-last": headers.get("x-requests-last", ""),
    }
    if not isinstance(payload, list):
        raise RuntimeError(f"Unexpected Odds API response for {sport}")
    for game in payload:
        game["sport_requested"] = sport
    return payload, usage


def match_game(schedule: pd.DataFrame, away: str | None, home: str | None, gameday: str) -> pd.Series | None:
    if not away or not home:
        return None
    match = schedule[
        (schedule["away_team"] == away)
        & (schedule["home_team"] == home)
        & (schedule["gameday"].astype(str) == gameday)
    ]
    if match.empty:
        match = schedule[(schedule["away_team"] == away) & (schedule["home_team"] == home)]
    if match.empty:
        return None
    return match.iloc[0]


def flatten_odds(games: list[dict], schedule: pd.DataFrame, ingested_at: datetime) -> tuple[pd.DataFrame, pd.DataFrame]:
    wide_rows: list[dict] = []
    long_rows: list[dict] = []

    for game in games:
        away_name = game.get("away_team") or ""
        home_name = game.get("home_team") or ""
        away = to_abbr(away_name)
        home = to_abbr(home_name)
        gameday = kickoff_et_date(game["commence_time"]) if game.get("commence_time") else None
        sched = match_game(schedule, away, home, gameday) if gameday else None

        base = {
            "odds_event_id": game.get("id"),
            "sport_key": game.get("sport_key") or game.get("sport_requested"),
            "commence_time": game.get("commence_time"),
            "gameday": gameday,
            "home_team_name": home_name,
            "away_team_name": away_name,
            "home_team": home,
            "away_team": away,
            "game_id": None if sched is None else sched.get("game_id"),
            "season": None if sched is None else sched.get("season"),
            "week": None if sched is None else sched.get("week"),
            "game_type": None if sched is None else sched.get("game_type"),
            "ingested_at": ingested_at.isoformat(),
        }

        for book in game.get("bookmakers") or []:
            markets = {m.get("key"): m for m in book.get("markets") or []}
            h2h = markets.get("h2h")
            spreads = markets.get("spreads")
            totals = markets.get("totals")

            def outcome(market: dict | None, name: str) -> tuple[object, object]:
                if not market:
                    return None, None
                hit = next((o for o in market.get("outcomes") or [] if o.get("name") == name), None)
                if not hit:
                    return None, None
                return hit.get("point"), hit.get("price")

            away_spread, away_spread_odds = outcome(spreads, away_name)
            home_spread, home_spread_odds = outcome(spreads, home_name)
            _, away_ml = outcome(h2h, away_name)
            _, home_ml = outcome(h2h, home_name)
            over = next((o for o in (totals or {}).get("outcomes", []) if o.get("name") == "Over"), None)
            under = next((o for o in (totals or {}).get("outcomes", []) if o.get("name") == "Under"), None)

            wide_rows.append(
                {
                    **base,
                    "bookmaker": book.get("key"),
                    "bookmaker_title": book.get("title"),
                    "book_last_update": book.get("last_update"),
                    "spread_line": home_spread,
                    "total_line": over.get("point") if over else None,
                    "away_moneyline": away_ml,
                    "home_moneyline": home_ml,
                    "away_spread_odds": away_spread_odds,
                    "home_spread_odds": home_spread_odds,
                    "over_odds": over.get("price") if over else None,
                    "under_odds": under.get("price") if under else None,
                    "source": "odds_api",
                }
            )

            for market in book.get("markets") or []:
                for out in market.get("outcomes") or []:
                    side_name = out.get("name")
                    if market.get("key") == "spreads":
                        side = "home" if side_name == home_name else "away" if side_name == away_name else side_name
                    elif market.get("key") == "totals":
                        side = (side_name or "").lower()
                    elif market.get("key") == "h2h":
                        side = "home" if side_name == home_name else "away" if side_name == away_name else side_name
                    else:
                        side = side_name
                    long_rows.append(
                        {
                            **base,
                            "bookmaker": book.get("key"),
                            "bookmaker_title": book.get("title"),
                            "market": market.get("key"),
                            "side": side,
                            "outcome_name": side_name,
                            "line": out.get("point"),
                            "price": out.get("price"),
                            "market_last_update": market.get("last_update"),
                            "source": "odds_api",
                        }
                    )

    return pd.DataFrame(wide_rows), pd.DataFrame(long_rows)


def extract_closing_lines(schedule: pd.DataFrame) -> pd.DataFrame:
    cols = [
        "game_id",
        "season",
        "week",
        "game_type",
        "gameday",
        "home_team",
        "away_team",
        "spread_line",
        "total_line",
        "away_moneyline",
        "home_moneyline",
        "away_spread_odds",
        "home_spread_odds",
        "under_odds",
        "over_odds",
    ]
    available = [c for c in cols if c in schedule.columns]
    closing = schedule[available].copy()
    closing["source"] = "nflverse"
    closing["bookmaker"] = "nflverse"
    return closing


def download_odds(*, include_preseason: bool = True, regions: str = DEFAULT_REGIONS, markets: str = DEFAULT_MARKETS) -> None:
    key = odds_api_key()
    if not key:
        raise SystemExit(
            "Missing ODDS_API_KEY. It should already be in your user environment "
            "or in C:\\Users\\wyatt\\nfl_predictions\\.env"
        )

    schedule = load_schedule()
    ingested_at = datetime.now(timezone.utc)
    sports = SPORTS if include_preseason else ("americanfootball_nfl",)

    games: list[dict] = []
    usage: dict[str, str] = {}
    for sport in sports:
        try:
            sport_games, usage = fetch_sport_odds(sport, key, regions, markets)
        except Exception as exc:  # noqa: BLE001
            print(f"{sport}: skipped ({exc})")
            continue
        print(f"{sport}: {len(sport_games)} events")
        games.extend(sport_games)

    wide, long = flatten_odds(games, schedule, ingested_at)
    closing = extract_closing_lines(schedule)

    ODDS_DIR.mkdir(parents=True, exist_ok=True)
    snapshots = ODDS_DIR / "snapshots"
    snapshots.mkdir(exist_ok=True)
    stamp = ingested_at.strftime("%Y%m%dT%H%M%SZ")

    raw_path = ODDS_DIR / "odds_latest.json"
    raw_path.write_text(
        json.dumps(
            {
                "ingested_at": ingested_at.isoformat(),
                "headers": usage,
                "games": games,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    wide_path = ODDS_DIR / "live_odds.parquet"
    long_path = ODDS_DIR / "live_lines.parquet"
    closing_path = ODDS_DIR / "closing_lines.parquet"
    wide.to_parquet(wide_path, index=False)
    long.to_parquet(long_path, index=False)
    closing.to_parquet(closing_path, index=False)
    if not long.empty:
        long.to_parquet(snapshots / f"live_lines_{stamp}.parquet", index=False)

    matched = 0 if wide.empty else int(wide["game_id"].notna().sum())
    books = 0 if wide.empty else wide["bookmaker"].nunique()
    print(f"Live odds rows: {len(wide):,} across {books} books ({matched:,} matched to a schedule game_id)")
    print(f"Live line rows: {len(long):,}")
    print(f"Closing lines from nflverse schedule: {len(closing):,}")
    if usage:
        print(f"Odds API requests remaining: {usage.get('x-requests-remaining')}")
    print(f"Wrote {wide_path.name}, {long_path.name}, {closing_path.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-preseason", action="store_true", help="Skip the preseason sport key")
    parser.add_argument("--regions", default=DEFAULT_REGIONS)
    parser.add_argument("--markets", default=DEFAULT_MARKETS)
    args = parser.parse_args()
    download_odds(include_preseason=not args.no_preseason, regions=args.regions, markets=args.markets)
    return 0


if __name__ == "__main__":
    sys.exit(main())
