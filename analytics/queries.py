from __future__ import annotations

import duckdb
import pandas as pd
from typing import Any

from analytics.db import missing_reason, view_exists
from analytics.types import TableResult


POINTS_SQL = """
SELECT
    team,
    COUNT(*) AS games,
    SUM(points_for) AS points_for,
    SUM(points_against) AS points_against,
    SUM(points_for) - SUM(points_against) AS point_diff,
    AVG(points_for) AS ppg,
    AVG(points_against) AS papg
FROM fact_team_game
WHERE season = ?
  AND game_type = 'REG'
  AND points_for IS NOT NULL
  AND points_against IS NOT NULL
  AND (? IS NULL OR week <= ?)
GROUP BY team
ORDER BY point_diff DESC, ppg DESC
"""


OFFENSE_SQL = """
SELECT
    team,
    SUM(plays) AS snaps,
    SUM(epa) / NULLIF(SUM(off_epa_plays), 0) AS off_epa_per_play,
    SUM(successes) / NULLIF(SUM(success_plays), 0) AS success_rate,
    SUM(yards) / NULLIF(SUM(plays), 0) AS yards_per_play,
    SUM(pass_epa) / NULLIF(SUM(pass_epa_plays), 0) AS pass_epa_per_play,
    SUM(rush_epa) / NULLIF(SUM(rush_epa_plays), 0) AS rush_epa_per_play,
    SUM(COALESCE(passing_yards, 0)) AS passing_yards,
    SUM(COALESCE(rushing_yards, 0)) AS rushing_yards,
    SUM(COALESCE(touchdowns, 0)) AS tds,
    SUM(COALESCE(interceptions, 0)) AS ints,
    SUM(COALESCE(sacks_taken, 0)) AS sacks_taken
FROM fact_team_game
WHERE season = ?
  AND game_type = 'REG'
  AND plays IS NOT NULL
  AND (? IS NULL OR week <= ?)
GROUP BY team
ORDER BY off_epa_per_play DESC
"""


DEFENSE_SQL = """
SELECT
    team,
    SUM(def_plays) AS snaps,
    SUM(epa_allowed) / NULLIF(SUM(def_epa_plays), 0) AS def_epa_per_play,
    SUM(successes_allowed) / NULLIF(SUM(def_success_plays), 0) AS success_rate_allowed,
    SUM(yards_allowed) / NULLIF(SUM(def_plays), 0) AS yards_per_play_allowed,
    SUM(pass_epa_allowed_sum) / NULLIF(SUM(def_pass_plays), 0) AS pass_epa_allowed,
    SUM(rush_epa_allowed_sum) / NULLIF(SUM(def_rush_plays), 0) AS rush_epa_allowed,
    SUM(COALESCE(sacks, 0)) AS sacks,
    SUM(COALESCE(def_interceptions, 0)) AS ints,
    SUM(COALESCE(fumbles_recovered, 0)) AS fumbles_recovered,
    SUM(COALESCE(touchdowns_allowed, 0)) AS tds_allowed
FROM fact_team_game
WHERE season = ?
  AND game_type = 'REG'
  AND def_plays IS NOT NULL
  AND (? IS NULL OR week <= ?)
GROUP BY team
ORDER BY def_epa_per_play ASC
"""


ODDS_SQL = """
SELECT gameday, week, away_team, home_team, spread_line, total_line,
       home_moneyline, away_moneyline, bookmaker
FROM fact_game_line
WHERE season = ? AND week = ? AND bookmaker = ?
  AND (line_source = 'live' OR line_source IS NULL)
ORDER BY gameday, home_team
"""


PICK_COLUMNS = [
    "gameday",
    "away_abbr",
    "home_abbr",
    "model_id",
    "spread_pick",
    "spread_confidence",
    "total_pick",
    "total_confidence",
    "proj_home_score",
    "proj_away_score",
]


GRADES_SQL = """
SELECT
    model_id,
    AVG(CASE WHEN spread_push IS NOT TRUE THEN CAST(spread_correct AS DOUBLE) END) AS ats,
    AVG(CASE WHEN total_push IS NOT TRUE THEN CAST(total_correct AS DOUBLE) END) AS ou,
    COUNT(CASE WHEN spread_push IS NOT TRUE THEN 1 END) AS n_spread,
    COUNT(CASE WHEN total_push IS NOT TRUE THEN 1 END) AS n_total
FROM fact_prediction_grade
WHERE season = ?
  AND (? IS NULL OR week = ?)
GROUP BY 1
ORDER BY ats DESC NULLS LAST
"""


def team_points(con: duckdb.DuckDBPyConnection, season: int, week: int | None = None) -> TableResult:
    reason = missing_reason(con, "fact_team_game")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(POINTS_SQL, [season, week, week]).df()
    return TableResult(frame)


def offense_epa(con: duckdb.DuckDBPyConnection, season: int, week: int | None = None) -> TableResult:
    reason = missing_reason(con, "fact_play", "fact_team_game")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(OFFENSE_SQL, [season, week, week]).df()
    return TableResult(frame)


def defense_epa(con: duckdb.DuckDBPyConnection, season: int, week: int | None = None) -> TableResult:
    reason = missing_reason(con, "fact_play", "fact_team_game")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(DEFENSE_SQL, [season, week, week]).df()
    return TableResult(frame)


def net_unit(con: duckdb.DuckDBPyConnection, season: int, week: int | None = None) -> TableResult:
    off = offense_epa(con, season, week)
    if off.reason:
        return off
    deff = defense_epa(con, season, week)
    if deff.reason:
        return deff
    pts = team_points(con, season, week)
    if pts.reason:
        return pts
    net = off.frame.merge(deff.frame, on="team", suffixes=("_off", "_def"))
    net["net_epa"] = net["off_epa_per_play"] - net["def_epa_per_play"]
    net = net.merge(pts.frame[["team", "ppg", "papg", "point_diff"]], on="team", how="left")
    net = net.sort_values("net_epa", ascending=False)
    cols = ["team", "off_epa_per_play", "def_epa_per_play", "net_epa", "ppg", "papg", "point_diff"]
    return TableResult(net[cols].reset_index(drop=True))


WEEKLY_NET_SQL = """
SELECT team, COUNT(*) AS weeks, STDDEV_SAMP(net_epa) AS week_net_std
FROM fact_team_week
WHERE season = ?
  AND (? IS NULL OR week <= ?)
GROUP BY team
"""


def efficiency_board(con: duckdb.DuckDBPyConnection, season: int, week: int | None = None) -> TableResult:
    """Rank teams by snap-weighted net EPA and attach week-to-week net EPA swing."""
    off = offense_epa(con, season, week)
    if off.reason:
        return off
    deff = defense_epa(con, season, week)
    if deff.reason:
        return deff
    if off.frame.empty or deff.frame.empty:
        return TableResult(pd.DataFrame())
    if not view_exists(con, "fact_team_week"):
        weekly = pd.DataFrame(columns=["team", "weeks", "week_net_std"])
    else:
        weekly = con.execute(WEEKLY_NET_SQL, [season, week, week]).df()
    frame = off.frame[["team", "off_epa_per_play"]].merge(
        deff.frame[["team", "def_epa_per_play"]],
        on="team",
        how="inner",
    )
    frame["net_epa"] = frame["off_epa_per_play"] - frame["def_epa_per_play"]
    frame = frame.merge(weekly, on="team", how="left")
    frame = frame.sort_values(["net_epa", "team"], ascending=[False, True]).reset_index(drop=True)
    frame.insert(0, "rank", frame.index + 1)
    for col in ("off_epa_per_play", "def_epa_per_play", "net_epa", "week_net_std"):
        if col in frame.columns:
            frame[col] = frame[col].round(3)
    cols = ["rank", "team", "weeks", "off_epa_per_play", "def_epa_per_play", "net_epa", "week_net_std"]
    return TableResult(frame[cols])


def live_odds_board(
    con: duckdb.DuckDBPyConnection,
    season: int,
    week: int,
    bookmaker: str,
) -> TableResult:
    reason = missing_reason(con, "fact_game_line")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(ODDS_SQL, [season, week, bookmaker]).df()
    if frame.empty:
        return TableResult(frame, "no_live_odds")
    return TableResult(frame)


def latest_prediction_snapshot(con: duckdb.DuckDBPyConnection, season: int, week: int) -> TableResult:
    reason = missing_reason(con, "fact_game_prediction")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(
        """
        SELECT *
        FROM fact_game_prediction
        WHERE season = ? AND week = ?
        """,
        [season, week],
    ).df()
    if frame.empty:
        return TableResult(frame, "no_predictions")
    return TableResult(frame)


def latest_picks(con: duckdb.DuckDBPyConnection, season: int, week: int) -> TableResult:
    snapshot = latest_prediction_snapshot(con, season, week)
    if snapshot.reason:
        return snapshot
    frame = snapshot.frame.copy()
    for col in PICK_COLUMNS:
        if col not in frame.columns:
            frame[col] = None
    projected = frame.loc[:, PICK_COLUMNS].copy()
    projected["_ensemble"] = projected["model_id"].ne("ensemble")
    projected = (
        projected.sort_values(["_ensemble", "model_id", "gameday"], kind="mergesort")
        .drop(columns="_ensemble")
        .reset_index(drop=True)
    )
    return TableResult(projected)


def model_grades(
    con: duckdb.DuckDBPyConnection,
    season: int,
    week: int | None = None,
) -> TableResult:
    reason = missing_reason(con, "fact_prediction_grade")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(GRADES_SQL, [season, week, week]).df()
    if frame.empty:
        return TableResult(frame, "no_grades")
    return TableResult(frame)


def historical_win_pct(
    con: duckdb.DuckDBPyConnection,
    team: str | None = None,
    min_season: int = 2010,
) -> TableResult:
    """Return seasonal win percentage for one or all teams."""
    reason = missing_reason(con, "dim_game")
    if reason:
        return TableResult(pd.DataFrame(), reason)

    team_filter = f"AND (home_team = '{team}' OR away_team = '{team}')" if team else ""

    sql = f"""
    WITH results AS (
        SELECT
            season,
            CASE
                WHEN home_score > away_score THEN home_team
                WHEN away_score > home_score THEN away_team
                ELSE NULL
            END as winner,
            CASE
                WHEN home_score < away_score THEN home_team
                WHEN away_score < home_score THEN away_team
                ELSE NULL
            END as loser
        FROM dim_game
        WHERE season >= {min_season}
          AND game_type = 'REG'
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
          {team_filter}
    ),
    season_record AS (
        SELECT
            season,
            COUNT(CASE WHEN winner IS NOT NULL THEN 1 END) as wins,
            COUNT(CASE WHEN loser IS NOT NULL THEN 1 END) as losses,
            COUNT(*) as games
        FROM results
        GROUP BY season
    )
    SELECT
        season,
        wins,
        losses,
        games,
        ROUND(CAST(wins AS DOUBLE) / NULLIF(games, 0), 3) as win_pct,
        ROUND(CAST(wins AS DOUBLE) / NULLIF(games, 0) * 100, 1) as win_pct_pct
    FROM season_record
    ORDER BY season ASC
    """
    frame = con.execute(sql).df()
    return TableResult(frame)
