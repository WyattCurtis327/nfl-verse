from pathlib import Path

import pandas as pd
import pytest

from analytics.db import view_exists
from tests.warehouse import build_from_frames


def _schedules() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "game_id": "2025_01_SF_SEA",
                "season": 2025,
                "week": 1,
                "game_type": "REG",
                "home_team": "SEA",
                "away_team": "SF",
                "home_score": 24,
                "away_score": 17,
                "gameday": "2025-09-07",
            },
            {
                "game_id": "2025_19_SEA_KC",
                "season": 2025,
                "week": 19,
                "game_type": "POST",
                "home_team": "KC",
                "away_team": "SEA",
                "home_score": 28,
                "away_score": 21,
                "gameday": "2026-01-11",
            },
        ]
    )


def _play(**overrides) -> dict:
    row = {
        "season": 2025,
        "week": 1,
        "game_id": "2025_01_SF_SEA",
        "posteam": "SEA",
        "defteam": "SF",
        "play_type": "pass",
        "epa": 0.0,
        "qb_epa": 0.0,
        "success": 1,
        "yards_gained": 0,
        "passing_yards": 0,
        "rushing_yards": 0,
        "receiving_yards": 0,
        "complete_pass": 0,
        "pass_touchdown": 0,
        "rush_touchdown": 0,
        "touchdown": 0,
        "interception": 0,
        "sack": 0,
        "fumble_lost": 0,
        "passer_player_id": None,
        "passer_player_name": None,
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
    row.update(overrides)
    return row


def _pbp() -> pd.DataFrame:
    return pd.DataFrame(
        [
            _play(
                posteam="SEA",
                defteam="SF",
                play_type="pass",
                epa=0.4,
                qb_epa=0.5,
                yards_gained=12,
                passing_yards=12,
                receiving_yards=12,
                complete_pass=1,
                pass_touchdown=1,
                touchdown=1,
                success=1,
                passer_player_id="00-QB",
                passer_player_name="P.QB",
                receiver_player_id="00-WR",
                receiver_player_name="W.R",
                td_player_id="00-WR",
            ),
            _play(
                posteam="SEA",
                defteam="SF",
                play_type="run",
                epa=0.1,
                yards_gained=5,
                rushing_yards=5,
                success=1,
                rusher_player_id="00-QB",
                rusher_player_name="P.QB",
                fumble_lost=1,
                fumbled_1_player_id="00-QB",
                fumbled_1_player_name="P.QB",
                fumbled_1_team="SEA",
            ),
            _play(
                posteam="SF",
                defteam="SEA",
                play_type="pass",
                epa=-1.0,
                qb_epa=-1.0,
                yards_gained=-7,
                sack=1,
                success=0,
                passer_player_id="00-SF",
                passer_player_name="S.F",
                half_sack_1_player_id="00-D1",
                half_sack_1_player_name="D.One",
                half_sack_2_player_id="00-D2",
                half_sack_2_player_name="D.Two",
                qb_hit_1_player_id="00-D1",
                qb_hit_1_player_name="D.One",
                solo_tackle_1_player_id="00-D1",
                solo_tackle_1_player_name="D.One",
                tackle_for_loss_1_player_id="00-D1",
                tackle_for_loss_1_player_name="D.One",
            ),
            _play(
                posteam="SF",
                defteam="SEA",
                play_type="run",
                epa=-0.2,
                yards_gained=2,
                rushing_yards=2,
                success=0,
                rusher_player_id="00-RB",
                rusher_player_name="R.B",
                tackle_with_assist_1_player_id="00-D1",
                tackle_with_assist_1_player_name="D.One",
                assist_tackle_1_player_id="00-D3",
                assist_tackle_1_player_name="D.Three",
            ),
            _play(play_type="punt", epa=0.9, yards_gained=40),
            _play(
                game_id="2025_19_SEA_KC",
                week=19,
                posteam="SEA",
                defteam="KC",
                play_type="pass",
                epa=1.0,
                qb_epa=1.0,
                yards_gained=20,
                passing_yards=20,
                passer_player_id="00-QB",
                passer_player_name="P.QB",
            ),
            _play(
                game_id="2025_19_SEA_KC",
                week=19,
                posteam="SEA",
                defteam="KC",
                play_type="qb_kneel",
                epa=-0.3,
                yards_gained=-1,
                rushing_yards=-1,
                rusher_player_id="00-QB",
                rusher_player_name="P.QB",
            ),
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
                "gsis_id": "00-QB",
                "season": 2025,
                "week": 1,
                "team": "SEA",
                "full_name": "Patrick Test",
                "position": "QB",
                "status": "ACT",
            },
            {
                "gsis_id": "00-QB",
                "season": 2026,
                "week": 1,
                "team": "KC",
                "full_name": "Patrick Test",
                "position": "QB",
                "status": "ACT",
            },
            {
                "gsis_id": "00-D1",
                "season": 2025,
                "week": 1,
                "team": "SF",
                "full_name": "Defender One",
                "position": "LB",
                "status": "ACT",
            },
        ]
    )


@pytest.fixture
def warehouse(tmp_path: Path):
    con = build_from_frames(
        tmp_path,
        pbp=_pbp(),
        schedules=_schedules(),
        rosters=_rosters(),
    )
    try:
        yield con
    finally:
        con.close()


def test_missing_sources_drop_stat_views(tmp_path: Path):
    con = build_from_frames(tmp_path)
    try:
        for name in ("fact_team_game", "fact_player_game", "fact_play"):
            assert not view_exists(con, name)
    finally:
        con.close()


def test_team_offense_is_scrimmage_only(warehouse):
    frame = warehouse.execute(
        """
        SELECT *
        FROM fact_team_game
        WHERE team = 'SEA' AND game_type = 'REG'
        """
    ).df()
    assert len(frame) == 1
    row = frame.iloc[0]
    assert int(row["plays"]) == 2
    assert int(row["pass_plays"]) == 1
    assert int(row["rush_plays"]) == 1
    assert row["off_epa_per_play"] == 0.25
    assert row["passing_yards"] == 12
    assert row["rushing_yards"] == 5
    assert int(row["touchdowns"]) == 1
    assert row["opponent"] == "SF"
    post = warehouse.execute(
        "SELECT plays, passing_yards FROM fact_team_game WHERE game_type = 'POST' AND plays IS NOT NULL"
    ).df()
    assert len(post) == 1
    assert int(post.iloc[0]["plays"]) == 1
    assert post.iloc[0]["passing_yards"] == 20


def test_team_defense_epa_is_offense_epa_allowed(warehouse):
    row = warehouse.execute(
        "SELECT * FROM fact_team_game WHERE team = 'SEA' AND game_type = 'REG'"
    ).df().iloc[0]
    assert int(row["plays"]) == 2
    assert row["epa_allowed"] == -1.2
    assert row["def_epa_per_play"] == -0.6
    assert row["sacks"] == 1
    assert row["opponent"] == "SF"
    rolled = warehouse.execute(
        """
        SELECT SUM(epa_allowed) / SUM(def_epa_plays) AS epa
        FROM fact_team_game
        WHERE team = 'SEA' AND game_type = 'REG'
        """
    ).fetchone()[0]
    assert rolled == row["def_epa_per_play"]


def test_player_offense_box_score_matches_team_yards(warehouse):
    qb = warehouse.execute(
        """
        SELECT *
        FROM fact_player_game
        WHERE player_id = '00-QB' AND game_type = 'REG'
        """
    ).df()
    assert len(qb) == 1
    row = qb.iloc[0]
    assert row["player_name"] == "P.QB"
    assert row["full_name"] == "Patrick Test"
    assert row["position"] == "QB"
    assert int(row["attempts"]) == 1
    assert int(row["completions"]) == 1
    assert row["passing_yards"] == 12
    assert row["passing_epa"] == 0.5
    assert int(row["carries"]) == 1
    assert row["rushing_yards"] == 5
    assert row["rushing_epa"] == 0.1
    assert int(row["fumbles_lost"]) == 1
    assert int(row["sacks_suffered"]) == 0

    wr = warehouse.execute(
        "SELECT * FROM fact_player_game WHERE player_id = '00-WR'"
    ).df().iloc[0]
    assert int(wr["targets"]) == 1
    assert int(wr["receptions"]) == 1
    assert wr["receiving_yards"] == 12
    assert int(wr["receiving_tds"]) == 1

    team_pass = warehouse.execute(
        "SELECT passing_yards FROM fact_team_game WHERE team = 'SEA' AND game_type = 'REG'"
    ).fetchone()[0]
    player_pass = warehouse.execute(
        """
        SELECT SUM(passing_yards)
        FROM fact_player_game
        WHERE team = 'SEA' AND game_type = 'REG'
        """
    ).fetchone()[0]
    assert player_pass == team_pass


def test_player_defense_splits_half_sacks_and_tackles(warehouse):
    d1 = warehouse.execute(
        "SELECT * FROM fact_player_game WHERE player_id = '00-D1'"
    ).df().iloc[0]
    assert d1["full_name"] == "Defender One"
    assert d1["position"] == "LB"
    assert d1["team"] == "SEA"
    assert d1["player_sacks"] == 0.5
    assert d1["sack_yards"] == 3.5
    assert int(d1["qb_hits"]) == 1
    assert int(d1["solo_tackles"]) == 1
    assert int(d1["tackles_with_assist"]) == 1
    assert int(d1["tackles"]) == 2
    assert int(d1["tackles_for_loss"]) == 1
    assert d1["tfl_yards"] == 7

    d2 = warehouse.execute(
        "SELECT player_sacks, sack_yards FROM fact_player_game WHERE player_id = '00-D2'"
    ).fetchone()
    assert d2 == (0.5, 3.5)

    d3 = warehouse.execute(
        "SELECT assisted_tackles, tackles FROM fact_player_game WHERE player_id = '00-D3'"
    ).fetchone()
    assert int(d3[0]) == 1
    assert int(d3[1]) == 0

    sacked = warehouse.execute(
        """
        SELECT sacks_suffered
        FROM fact_player_game
        WHERE player_id = '00-SF'
        """
    ).fetchone()[0]
    assert sacked == 1
    assert warehouse.execute("SELECT SUM(player_sacks) FROM fact_player_game").fetchone()[0] == 1
