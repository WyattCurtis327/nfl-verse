from __future__ import annotations

import duckdb
import pandas as pd
from typing import Any

from analytics.db import missing_reason, view_exists
from analytics.types import TableResult


POINTS_SQL = """
WITH games AS (
    SELECT home_team AS team, home_score AS points_for, away_score AS points_against
    FROM schedules
    WHERE season = ?
      AND game_type = 'REG'
      AND home_score IS NOT NULL
      AND away_score IS NOT NULL
      AND (? IS NULL OR week <= ?)
    UNION ALL
    SELECT away_team AS team, away_score AS points_for, home_score AS points_against
    FROM schedules
    WHERE season = ?
      AND game_type = 'REG'
      AND home_score IS NOT NULL
      AND away_score IS NOT NULL
      AND (? IS NULL OR week <= ?)
)
SELECT
    team,
    COUNT(*) AS games,
    SUM(points_for) AS points_for,
    SUM(points_against) AS points_against,
    SUM(points_for) - SUM(points_against) AS point_diff,
    AVG(points_for) AS ppg,
    AVG(points_against) AS papg
FROM games
GROUP BY team
ORDER BY point_diff DESC, ppg DESC
"""


OFFENSE_SQL = """
WITH plays AS (
    SELECT
        p.posteam AS team,
        p.play_type,
        p.epa,
        p.success,
        p.yards_gained,
        p.passing_yards,
        p.rushing_yards,
        p.interception,
        p.sack,
        p.touchdown
    FROM pbp p
    INNER JOIN schedules s USING (game_id)
    WHERE p.season = ?
      AND s.game_type = 'REG'
      AND p.posteam IS NOT NULL
      AND p.play_type IN ('pass', 'run')
      AND (? IS NULL OR s.week <= ?)
)
SELECT
    team,
    COUNT(*) AS snaps,
    AVG(epa) AS off_epa_per_play,
    AVG(CAST(success AS DOUBLE)) AS success_rate,
    AVG(yards_gained) AS yards_per_play,
    AVG(epa) FILTER (WHERE play_type = 'pass') AS pass_epa_per_play,
    AVG(epa) FILTER (WHERE play_type = 'run') AS rush_epa_per_play,
    SUM(COALESCE(passing_yards, 0)) AS passing_yards,
    SUM(COALESCE(rushing_yards, 0)) AS rushing_yards,
    SUM(COALESCE(touchdown, 0)) AS tds,
    SUM(COALESCE(interception, 0)) AS ints,
    SUM(COALESCE(sack, 0)) AS sacks_taken
FROM plays
GROUP BY team
ORDER BY off_epa_per_play DESC
"""


DEFENSE_SQL = """
WITH plays AS (
    SELECT
        p.defteam AS team,
        p.play_type,
        p.epa,
        p.success,
        p.yards_gained,
        p.interception,
        p.sack,
        p.fumble_lost,
        p.touchdown
    FROM pbp p
    INNER JOIN schedules s USING (game_id)
    WHERE p.season = ?
      AND s.game_type = 'REG'
      AND p.defteam IS NOT NULL
      AND p.play_type IN ('pass', 'run')
      AND (? IS NULL OR s.week <= ?)
)
SELECT
    team,
    COUNT(*) AS snaps,
    AVG(epa) AS def_epa_per_play,
    AVG(CAST(success AS DOUBLE)) AS success_rate_allowed,
    AVG(yards_gained) AS yards_per_play_allowed,
    AVG(epa) FILTER (WHERE play_type = 'pass') AS pass_epa_allowed,
    AVG(epa) FILTER (WHERE play_type = 'run') AS rush_epa_allowed,
    SUM(COALESCE(sack, 0)) AS sacks,
    SUM(COALESCE(interception, 0)) AS ints,
    SUM(COALESCE(fumble_lost, 0)) AS fumbles_recovered,
    SUM(COALESCE(touchdown, 0)) AS tds_allowed
FROM plays
GROUP BY team
ORDER BY def_epa_per_play ASC
"""


ODDS_SQL = """
SELECT gameday, week, away_team, home_team, spread_line, total_line,
       home_moneyline, away_moneyline, bookmaker
FROM live_odds
WHERE season = ? AND week = ? AND bookmaker = ?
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
FROM prediction_grades
WHERE season = ?
  AND (? IS NULL OR week = ?)
GROUP BY 1
ORDER BY ats DESC NULLS LAST
"""


def team_points(con: duckdb.DuckDBPyConnection, season: int, week: int | None = None) -> TableResult:
    reason = missing_reason(con, "schedules")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(POINTS_SQL, [season, week, week, season, week, week]).df()
    return TableResult(frame)


def offense_epa(con: duckdb.DuckDBPyConnection, season: int, week: int | None = None) -> TableResult:
    reason = missing_reason(con, "pbp", "schedules")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(OFFENSE_SQL, [season, week, week]).df()
    return TableResult(frame)


def defense_epa(con: duckdb.DuckDBPyConnection, season: int, week: int | None = None) -> TableResult:
    reason = missing_reason(con, "pbp", "schedules")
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
WITH off AS (
    SELECT s.week, p.posteam AS team, AVG(p.epa) AS off_epa
    FROM pbp p
    INNER JOIN schedules s USING (game_id)
    WHERE p.season = ?
      AND s.game_type = 'REG'
      AND p.posteam IS NOT NULL
      AND p.play_type IN ('pass', 'run')
      AND (? IS NULL OR s.week <= ?)
    GROUP BY 1, 2
),
def AS (
    SELECT s.week, p.defteam AS team, AVG(p.epa) AS def_epa
    FROM pbp p
    INNER JOIN schedules s USING (game_id)
    WHERE p.season = ?
      AND s.game_type = 'REG'
      AND p.defteam IS NOT NULL
      AND p.play_type IN ('pass', 'run')
      AND (? IS NULL OR s.week <= ?)
    GROUP BY 1, 2
),
weekly AS (
    SELECT o.team, o.week, o.off_epa - d.def_epa AS net_epa
    FROM off o
    INNER JOIN def d ON o.team = d.team AND o.week = d.week
)
SELECT team, COUNT(*) AS weeks, STDDEV_SAMP(net_epa) AS week_net_std
FROM weekly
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
    weekly = con.execute(WEEKLY_NET_SQL, [season, week, week, season, week, week]).df()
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
        frame[col] = frame[col].round(3)
    cols = ["rank", "team", "weeks", "off_epa_per_play", "def_epa_per_play", "net_epa", "week_net_std"]
    return TableResult(frame[cols])


def live_odds_board(
    con: duckdb.DuckDBPyConnection,
    season: int,
    week: int,
    bookmaker: str,
) -> TableResult:
    reason = missing_reason(con, "live_odds")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(ODDS_SQL, [season, week, bookmaker]).df()
    if frame.empty:
        return TableResult(frame, "no_live_odds")
    return TableResult(frame)


def latest_prediction_snapshot(con: duckdb.DuckDBPyConnection, season: int, week: int) -> TableResult:
    reason = missing_reason(con, "game_predictions")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(
        """
        WITH latest AS (
            SELECT MAX(predicted_at) AS predicted_at
            FROM game_predictions
            WHERE season = ? AND week = ?
        )
        SELECT *
        FROM game_predictions
        WHERE season = ? AND week = ?
          AND predicted_at = (SELECT predicted_at FROM latest)
        """,
        [season, week, season, week],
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
    reason = missing_reason(con, "prediction_grades")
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
    reason = missing_reason(con, "schedules")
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
        FROM schedules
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
