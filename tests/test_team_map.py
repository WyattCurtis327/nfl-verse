from __future__ import annotations

from pathlib import Path

import pandas as pd

from common import current_team_key, to_abbr
from tests.test_semantic_views import _pbp, _rosters, _schedules
from tests.warehouse import build_from_frames


LEGACY_TO_CURRENT = {
    "OAK": "LV",
    "STL": "LA",
    "SL": "LA",
    "LAR": "LA",
    "SD": "LAC",
    "PHX": "ARI",
    "ARZ": "ARI",
    "JAC": "JAX",
    "WSH": "WAS",
    "BLT": "BAL",
    "CLV": "CLE",
    "HST": "HOU",
}

CURRENT_CODES = (
    "ARI",
    "LA",
    "LAC",
    "LV",
    "JAX",
    "WAS",
    "BAL",
    "CLE",
    "HOU",
    "SEA",
)


def test_legacy_codes_map_to_current_and_current_stays() -> None:
    for source, key in LEGACY_TO_CURRENT.items():
        assert current_team_key(source) == key
        assert to_abbr(source) == key
    for code in CURRENT_CODES:
        assert current_team_key(code) == code
        assert to_abbr(code) == code
    assert to_abbr("Oakland Raiders") == "LV"
    assert to_abbr("Los Angeles Rams") == "LA"
    assert to_abbr("Las Vegas Raiders") == "LV"


def test_warehouse_maps_legacy_teams_and_keeps_current(tmp_path: Path) -> None:
    schedules = pd.concat(
        [
            _schedules(),
            pd.DataFrame(
                [
                    {
                        "game_id": "2019_01_OAK_DEN",
                        "season": 2019,
                        "week": 1,
                        "game_type": "REG",
                        "home_team": "DEN",
                        "away_team": "OAK",
                        "home_score": 24,
                        "away_score": 16,
                        "gameday": "2019-09-09",
                    },
                    {
                        "game_id": "2020_01_LV_CAR",
                        "season": 2020,
                        "week": 1,
                        "game_type": "REG",
                        "home_team": "LV",
                        "away_team": "CAR",
                        "home_score": 34,
                        "away_score": 30,
                        "gameday": "2020-09-13",
                    },
                ]
            ),
        ],
        ignore_index=True,
    )
    rosters = pd.concat(
        [
            _rosters(),
            pd.DataFrame(
                [
                    {
                        "gsis_id": "00-ARZ",
                        "season": 2015,
                        "week": 1,
                        "team": "ARZ",
                        "full_name": "Arizona Alias",
                        "position": "WR",
                        "status": "ACT",
                    }
                ]
            ),
        ],
        ignore_index=True,
    )
    con = build_from_frames(
        tmp_path,
        pbp=_pbp(),
        schedules=schedules,
        rosters=rosters,
    )
    try:
        oak = con.execute(
            "SELECT home_team_key, away_team_key FROM dim_game WHERE game_id = '2019_01_OAK_DEN'"
        ).fetchone()
        assert oak == ("DEN", "LV")
        lv = con.execute(
            "SELECT home_team_key FROM dim_game WHERE game_id = '2020_01_LV_CAR'"
        ).fetchone()
        assert lv == ("LV",)
        blank = con.execute(
            "SELECT COUNT(*) FROM dim_team WHERE team_key IS NULL OR trim(team_key) = ''"
        ).fetchone()[0]
        assert blank == 0
        xref = dict(
            con.execute(
                "SELECT source_team, team_key FROM slv_conf_team_xref_hb WHERE source_team IN ('OAK', 'LV', 'ARZ', 'LAR', 'LA')"
            ).fetchall()
        )
        assert xref["OAK"] == "LV"
        assert xref["LV"] == "LV"
        assert xref["ARZ"] == "ARI"
        player = con.execute(
            "SELECT current_team, current_team_key FROM dim_player WHERE player_id = '00-ARZ'"
        ).fetchone()
        assert player == ("ARI", "ARI")
        season = con.execute(
            "SELECT team, team_key FROM dim_player_season WHERE gsis_id = '00-ARZ'"
        ).fetchone()
        assert season == ("ARZ", "ARI")
    finally:
        con.close()
