"""Rank 2026 rostered players by 2025 REG scoring using REAL MFL (Yahoo 864832) settings."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import pandas as pd

from common import FANTASY_ARTIFACTS_DIR
from weekly.setup_duckdb import setup

OUT = FANTASY_ARTIFACTS_DIR / "fantasy_2026_top100_league.csv"
POSITIONS = ("QB", "RB", "WR", "TE")
TOP_N = 100


def _season_pass_bonus(yards: float) -> float:
    bonus = 0.0
    if yards >= 4000:
        bonus += 1
    if yards >= 4500:
        bonus += 2
    if yards >= 5000:
        bonus += 3
    return bonus


def _rush_game_bonus(yards: float) -> float:
    bonus = 0.0
    if yards >= 130:
        bonus += 1
    if yards >= 175:
        bonus += 2
    if yards >= 200:
        bonus += 5
    return bonus


def _rec_game_bonus(yards: float) -> float:
    bonus = 0.0
    if yards >= 150:
        bonus += 1
    if yards >= 185:
        bonus += 2
    if yards >= 225:
        bonus += 3
    return bonus


def main() -> None:
    con = setup()
    season = con.sql(
        """
        SELECT player_id, pbp_name,
               SUM(pass_yds) AS pass_yds,
               SUM(pass_td) AS pass_td,
               SUM(ints) AS ints,
               SUM(rush_yds) AS rush_yds,
               SUM(rush_td) AS rush_td,
               SUM(rec) AS rec,
               SUM(rec_yds) AS rec_yds,
               SUM(rec_td) AS rec_td,
               SUM(fumbles_lost) AS fumbles_lost,
               SUM(two_pt) AS two_pt,
               SUM(return_td) AS return_td,
               COUNT(DISTINCT game_id) AS games
        FROM (
            SELECT
                p.game_id,
                p.passer_player_id AS player_id,
                ANY_VALUE(p.passer_player_name) AS pbp_name,
                SUM(COALESCE(p.passing_yards, 0)) AS pass_yds,
                SUM(COALESCE(p.pass_touchdown, 0)) AS pass_td,
                SUM(COALESCE(p.interception, 0)) AS ints,
                0.0 AS rush_yds, 0.0 AS rush_td, 0.0 AS rec, 0.0 AS rec_yds, 0.0 AS rec_td,
                SUM(CASE WHEN p.fumble_lost = 1 THEN 1 ELSE 0 END) AS fumbles_lost,
                SUM(CASE
                    WHEN LOWER(CAST(p.two_point_conv_result AS VARCHAR)) = 'success'
                    THEN 1 ELSE 0 END) AS two_pt,
                0.0 AS return_td
            FROM fact_play p
            INNER JOIN dim_game s USING (game_id)
            WHERE p.season = 2025 AND s.game_type = 'REG' AND p.passer_player_id IS NOT NULL
            GROUP BY p.game_id, p.passer_player_id

            UNION ALL
            SELECT
                p.game_id,
                p.rusher_player_id,
                ANY_VALUE(p.rusher_player_name),
                0, 0, 0,
                SUM(COALESCE(p.rushing_yards, 0)),
                SUM(COALESCE(p.rush_touchdown, 0)),
                0, 0, 0,
                SUM(CASE WHEN p.fumble_lost = 1 THEN 1 ELSE 0 END),
                SUM(CASE
                    WHEN LOWER(CAST(p.two_point_conv_result AS VARCHAR)) = 'success'
                    THEN 1 ELSE 0 END),
                0
            FROM fact_play p
            INNER JOIN dim_game s USING (game_id)
            WHERE p.season = 2025 AND s.game_type = 'REG' AND p.rusher_player_id IS NOT NULL
            GROUP BY p.game_id, p.rusher_player_id

            UNION ALL
            SELECT
                p.game_id,
                p.receiver_player_id,
                ANY_VALUE(p.receiver_player_name),
                0, 0, 0, 0, 0,
                SUM(COALESCE(p.complete_pass, 0)),
                SUM(COALESCE(p.receiving_yards, 0)),
                SUM(COALESCE(p.pass_touchdown, 0)),
                SUM(CASE WHEN p.fumble_lost = 1 THEN 1 ELSE 0 END),
                SUM(CASE
                    WHEN LOWER(CAST(p.two_point_conv_result AS VARCHAR)) = 'success'
                    THEN 1 ELSE 0 END),
                0
            FROM fact_play p
            INNER JOIN dim_game s USING (game_id)
            WHERE p.season = 2025 AND s.game_type = 'REG' AND p.receiver_player_id IS NOT NULL
            GROUP BY p.game_id, p.receiver_player_id

            UNION ALL
            SELECT
                p.game_id,
                COALESCE(p.kickoff_returner_player_id, p.punt_returner_player_id),
                ANY_VALUE(COALESCE(p.kickoff_returner_player_name, p.punt_returner_player_name)),
                0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
                SUM(COALESCE(p.return_touchdown, 0))
            FROM fact_play p
            INNER JOIN dim_game s USING (game_id)
            WHERE p.season = 2025 AND s.game_type = 'REG'
              AND COALESCE(p.kickoff_returner_player_id, p.punt_returner_player_id) IS NOT NULL
              AND COALESCE(p.return_touchdown, 0) > 0
            GROUP BY p.game_id, COALESCE(p.kickoff_returner_player_id, p.punt_returner_player_id)
        )
        GROUP BY player_id, pbp_name
        """
    ).df()

    games = con.sql(
        """
        SELECT player_id, game_id,
               SUM(rush_yds) AS rush_yds,
               SUM(rec_yds) AS rec_yds
        FROM (
            SELECT rusher_player_id AS player_id, game_id,
                   SUM(COALESCE(rushing_yards, 0)) AS rush_yds,
                   0.0 AS rec_yds
            FROM fact_play p
            INNER JOIN dim_game s USING (game_id)
            WHERE p.season = 2025 AND s.game_type = 'REG' AND rusher_player_id IS NOT NULL
            GROUP BY 1, 2
            UNION ALL
            SELECT receiver_player_id, game_id, 0,
                   SUM(COALESCE(receiving_yards, 0))
            FROM fact_play p
            INNER JOIN dim_game s USING (game_id)
            WHERE p.season = 2025 AND s.game_type = 'REG' AND receiver_player_id IS NOT NULL
            GROUP BY 1, 2
        )
        GROUP BY 1, 2
        """
    ).df()

    roster = con.sql(
        """
        SELECT
            gsis_id AS player_id,
            full_name,
            team,
            position,
            status,
            years_exp,
            depth_chart_position
        FROM dim_player_season
        WHERE season = 2026
          AND position IN ('QB', 'RB', 'WR', 'TE')
        QUALIFY ROW_NUMBER() OVER (
            PARTITION BY gsis_id
            ORDER BY CASE WHEN status = 'ACT' THEN 0 ELSE 1 END, team
        ) = 1
        """
    ).df()
    con.close()

    games["rush_bonus"] = games["rush_yds"].map(_rush_game_bonus)
    games["rec_bonus"] = games["rec_yds"].map(_rec_game_bonus)
    bonuses = games.groupby("player_id", as_index=False)[["rush_bonus", "rec_bonus"]].sum()

    frame = roster.merge(season, on="player_id", how="left").merge(bonuses, on="player_id", how="left")
    num_cols = [
        "pass_yds",
        "pass_td",
        "ints",
        "rush_yds",
        "rush_td",
        "rec",
        "rec_yds",
        "rec_td",
        "fumbles_lost",
        "two_pt",
        "return_td",
        "games",
        "rush_bonus",
        "rec_bonus",
    ]
    for col in num_cols:
        frame[col] = frame[col].fillna(0)
    frame["pass_bonus"] = frame["pass_yds"].map(_season_pass_bonus)
    frame["name"] = frame["full_name"].fillna(frame["pbp_name"])

    # REAL MFL / Yahoo 864832
    frame["league_pts"] = (
        0.04 * frame["pass_yds"]
        + 4 * frame["pass_td"]
        - 1 * frame["ints"]
        + 0.1 * frame["rush_yds"]
        + 6 * frame["rush_td"]
        + 0.1 * frame["rec_yds"]
        + 6 * frame["rec_td"]
        + 0.25 * frame["rec"]
        + 2 * frame["two_pt"]
        + 6 * frame["return_td"]
        - 2 * frame["fumbles_lost"]
        + frame["pass_bonus"]
        + frame["rush_bonus"]
        + frame["rec_bonus"]
    )
    frame["league_ppg"] = frame["league_pts"] / frame["games"].clip(lower=1)

    parts: list[pd.DataFrame] = []
    pd.set_option("display.max_rows", TOP_N)
    pd.set_option("display.width", 200)
    pd.set_option("display.float_format", lambda x: f"{x:,.1f}")

    for pos in POSITIONS:
        ranked = (
            frame[frame["position"] == pos]
            .sort_values(["league_pts", "league_ppg", "years_exp"], ascending=[False, False, True])
            .head(TOP_N)
            .copy()
        )
        ranked.insert(0, "rank", range(1, len(ranked) + 1))
        ranked["category"] = pos
        parts.append(ranked)
        print(f"\n=== {pos} top {len(ranked)} — REAL MFL 2025 REG ===")
        print(
            ranked[
                [
                    "rank",
                    "name",
                    "team",
                    "years_exp",
                    "games",
                    "pass_yds",
                    "pass_td",
                    "rush_yds",
                    "rush_td",
                    "rec",
                    "rec_yds",
                    "rec_td",
                    "pass_bonus",
                    "rush_bonus",
                    "rec_bonus",
                    "league_pts",
                    "league_ppg",
                ]
            ].to_string(index=False)
        )

    out = pd.concat(parts, ignore_index=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False)
    print(f"\nWrote {OUT} ({len(out)} rows)")


if __name__ == "__main__":
    main()
