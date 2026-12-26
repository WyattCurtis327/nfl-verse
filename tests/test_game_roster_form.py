from __future__ import annotations

import pandas as pd

from tests.warehouse import build_from_frames


def _schedules() -> pd.DataFrame:
    rows = []
    for week, game_id, day, home, away in (
        (1, "2025_01_SF_SEA", "2025-09-07", "SEA", "SF"),
        (2, "2025_02_SEA_SF", "2025-09-14", "SF", "SEA"),
        (3, "2025_03_SF_SEA", "2025-09-21", "SEA", "SF"),
    ):
        rows.append(
            {
                "game_id": game_id,
                "season": 2025,
                "week": week,
                "game_type": "REG",
                "home_team": home,
                "away_team": away,
                "home_score": 24,
                "away_score": 17,
                "gameday": day,
            }
        )
    return pd.DataFrame(rows)


def _play(game_id: str, week: int, player_id: str, yards: int) -> dict:
    return {
        "season": 2025,
        "week": week,
        "game_id": game_id,
        "posteam": "SEA",
        "defteam": "SF",
        "play_type": "pass",
        "epa": 0.5,
        "qb_epa": 0.5,
        "success": 1,
        "yards_gained": yards,
        "passing_yards": yards,
        "rushing_yards": 0,
        "receiving_yards": 0,
        "complete_pass": 1,
        "pass_touchdown": 0,
        "rush_touchdown": 0,
        "touchdown": 0,
        "interception": 0,
        "sack": 0,
        "fumble_lost": 0,
        "passer_player_id": player_id,
        "passer_player_name": "P.QB",
        "rusher_player_id": None,
        "rusher_player_name": None,
        "receiver_player_id": None,
        "receiver_player_name": None,
        "fumbled_1_player_id": None,
        "fumbled_1_player_name": None,
        "fumbled_1_team": None,
        "td_player_id": None,
        "solo_tackle_1_player_id": None,
        "solo_tackle_1_player_name": None,
        "solo_tackle_2_player_id": None,
        "solo_tackle_2_player_name": None,
        "tackle_with_assist_1_player_id": None,
        "tackle_with_assist_1_player_name": None,
        "tackle_with_assist_2_player_id": None,
        "tackle_with_assist_2_player_name": None,
        "assist_tackle_1_player_id": None,
        "assist_tackle_1_player_name": None,
        "assist_tackle_2_player_id": None,
        "assist_tackle_2_player_name": None,
        "assist_tackle_3_player_id": None,
        "assist_tackle_3_player_name": None,
        "assist_tackle_4_player_id": None,
        "assist_tackle_4_player_name": None,
        "tackle_for_loss_1_player_id": None,
        "tackle_for_loss_1_player_name": None,
        "tackle_for_loss_2_player_id": None,
        "tackle_for_loss_2_player_name": None,
        "sack_player_id": None,
        "sack_player_name": None,
        "half_sack_1_player_id": None,
        "half_sack_1_player_name": None,
        "half_sack_2_player_id": None,
        "half_sack_2_player_name": None,
        "qb_hit_1_player_id": None,
        "qb_hit_1_player_name": None,
        "qb_hit_2_player_id": None,
        "qb_hit_2_player_name": None,
        "interception_player_id": None,
        "interception_player_name": None,
        "pass_defense_1_player_id": None,
        "pass_defense_1_player_name": None,
        "pass_defense_2_player_id": None,
        "pass_defense_2_player_name": None,
        "forced_fumble_player_1_player_id": None,
        "forced_fumble_player_1_player_name": None,
        "forced_fumble_player_2_player_id": None,
        "forced_fumble_player_2_player_name": None,
        "fumble_recovery_1_player_id": None,
        "fumble_recovery_1_player_name": None,
        "fumble_recovery_1_team": None,
        "fumble_recovery_2_player_id": None,
        "fumble_recovery_2_player_name": None,
        "fumble_recovery_2_team": None,
        "safety_player_id": None,
        "safety_player_name": None,
    }


def _pbp() -> pd.DataFrame:
    return pd.DataFrame(
        [
            _play("2025_01_SF_SEA", 1, "00-QB", 10),
            _play("2025_02_SEA_SF", 2, "00-QB", 20),
            _play("2025_03_SF_SEA", 3, "00-QB", 40),
        ]
    )


def _rosters() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "gsis_id": "00-QB",
                "season": 2025,
                "week": 1,
                "team": "SEA",
                "full_name": "Patrick Test",
                "position": "QB",
                "status": "ACT",
            },
            {
                "gsis_id": "00-INA",
                "season": 2025,
                "week": 1,
                "team": "SEA",
                "full_name": "Inactive Test",
                "position": "WR",
                "status": "INA",
            },
            {
                "gsis_id": "00-RES",
                "season": 2025,
                "week": 1,
                "team": "SF",
                "full_name": "Reserve Test",
                "position": "LB",
                "status": "RES",
            },
        ]
    )


def test_week_3_uses_season_roster_and_two_prior_appearances(tmp_path):
    con = build_from_frames(
        tmp_path,
        pbp=_pbp(),
        schedules=_schedules(),
        rosters=_rosters(),
    )
    try:
        rows = con.execute(
            """
            SELECT player_id, roster_team_key, prior_games, passing_yards, is_inactive, roster_status
            FROM fact_game_roster_form
            WHERE game_id = '2025_03_SF_SEA'
            ORDER BY player_id
            """
        ).fetchall()
        by_player = {row[0]: row for row in rows}
        assert set(by_player) == {"00-QB", "00-INA", "00-RES"}
        assert by_player["00-QB"][1] == "SEA"
        assert by_player["00-QB"][2] == 2
        assert by_player["00-QB"][3] == 30
        assert by_player["00-INA"][4] is True
        assert by_player["00-INA"][2] == 0
        assert by_player["00-RES"][4] is False
        assert by_player["00-RES"][5] == "RES"
        week1 = con.execute(
            """
            SELECT prior_games, passing_yards
            FROM fact_game_roster_form
            WHERE game_id = '2025_01_SF_SEA' AND player_id = '00-QB'
            """
        ).fetchone()
        assert week1[0] == 0
        assert week1[1] is None
    finally:
        con.close()


def test_roster_form_fact_is_materialized_table(tmp_path):
    con = build_from_frames(
        tmp_path,
        pbp=_pbp(),
        schedules=_schedules(),
        rosters=_rosters(),
    )
    try:
        row = con.execute(
            """
            SELECT table_type
            FROM information_schema.tables
            WHERE table_schema = 'gold' AND table_name = 'fact_game_roster_form'
            """
        ).fetchone()
        assert row is not None
        assert row[0] == "BASE TABLE"
    finally:
        con.close()


def test_semantic_roster_form_exposes_rate_inputs(tmp_path):
    con = build_from_frames(
        tmp_path,
        pbp=_pbp(),
        schedules=_schedules(),
        rosters=_rosters(),
    )
    try:
        row = con.execute(
            """
            SELECT
                SUM(passing_epa) / NULLIF(SUM(dropbacks), 0) AS epa_per_dropback,
                prior_games
            FROM sem_game_roster_form
            WHERE game_id = '2025_03_SF_SEA' AND player_id = '00-QB'
            GROUP BY prior_games
            """
        ).fetchone()
        assert row[1] == 2
        assert abs(row[0] - 0.5) < 1e-9
    finally:
        con.close()
