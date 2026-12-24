import pandas as pd

from analytics.queries import (
    defense_epa,
    latest_picks,
    live_odds_board,
    model_grades,
    net_unit,
    offense_epa,
    team_points,
)
from tests.warehouse import register_table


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
            },
            {
                "game_id": "2025_02_SEA_LA",
                "season": 2025,
                "week": 2,
                "game_type": "REG",
                "home_team": "LA",
                "away_team": "SEA",
                "home_score": 10,
                "away_score": 20,
            },
        ]
    )


def _pbp() -> pd.DataFrame:
    rows = []
    for game_id, posteam, defteam, epa, play_type, success, yards in [
        ("2025_01_SF_SEA", "SEA", "SF", 0.4, "pass", 1, 12),
        ("2025_01_SF_SEA", "SF", "SEA", -0.2, "run", 0, 1),
        ("2025_02_SEA_LA", "SEA", "LA", 0.3, "run", 1, 8),
        ("2025_02_SEA_LA", "LA", "SEA", -0.1, "pass", 0, 2),
    ]:
        rows.append(
            {
                "game_id": game_id,
                "season": 2025,
                "posteam": posteam,
                "defteam": defteam,
                "epa": epa,
                "play_type": play_type,
                "success": success,
                "yards_gained": yards,
                "passing_yards": yards if play_type == "pass" else 0,
                "rushing_yards": yards if play_type == "run" else 0,
                "interception": 0,
                "sack": 0,
                "touchdown": 0,
                "fumble_lost": 0,
            }
        )
    return pd.DataFrame(rows)


def test_team_points_full_season(mem):
    register_table(mem, "schedules", _schedules())
    result = team_points(mem, 2025)
    assert result.reason is None
    sea = result.frame.set_index("team").loc["SEA"]
    assert int(sea["games"]) == 2
    assert sea["points_for"] == 44
    assert list(result.frame.columns) == [
        "team",
        "games",
        "points_for",
        "points_against",
        "point_diff",
        "ppg",
        "papg",
    ]


def test_team_points_through_week_1(mem):
    register_table(mem, "schedules", _schedules())
    result = team_points(mem, 2025, week=1)
    sea = result.frame.set_index("team").loc["SEA"]
    assert int(sea["games"]) == 1
    assert sea["points_for"] == 24


def test_team_points_missing_schedules(mem):
    result = team_points(mem, 2025)
    assert result.reason == "no_schedules"
    assert result.frame.empty


def test_offense_epa_higher_better(mem):
    register_table(mem, "schedules", _schedules())
    register_table(mem, "pbp", _pbp())
    result = offense_epa(mem, 2025)
    assert result.reason is None
    sea = result.frame.set_index("team").loc["SEA"]
    assert sea["off_epa_per_play"] > 0
    assert "pass_epa_per_play" in result.frame.columns


def test_defense_epa_lower_better(mem):
    register_table(mem, "schedules", _schedules())
    register_table(mem, "pbp", _pbp())
    result = defense_epa(mem, 2025)
    sea = result.frame.set_index("team").loc["SEA"]
    assert "def_epa_per_play" in result.frame.columns
    assert sea["def_epa_per_play"] < 0


def test_net_unit_joins_three_tables(mem):
    register_table(mem, "schedules", _schedules())
    register_table(mem, "pbp", _pbp())
    result = net_unit(mem, 2025)
    assert result.reason is None
    cols = list(result.frame.columns)
    assert cols == [
        "team",
        "off_epa_per_play",
        "def_epa_per_play",
        "net_epa",
        "ppg",
        "papg",
        "point_diff",
    ]
    sea = result.frame.set_index("team").loc["SEA"]
    assert sea["net_epa"] == sea["off_epa_per_play"] - sea["def_epa_per_play"]


def test_offense_missing_pbp(mem):
    register_table(mem, "schedules", _schedules())
    result = offense_epa(mem, 2025)
    assert result.reason == "no_pbp"


def test_live_odds_filters_book_week(mem):
    register_table(
        mem,
        "live_odds",
        pd.DataFrame(
            [
                {
                    "season": 2026,
                    "week": 1,
                    "gameday": "2026-09-10",
                    "away_team": "SF",
                    "home_team": "SEA",
                    "spread_line": -3.5,
                    "total_line": 44.5,
                    "home_moneyline": -180,
                    "away_moneyline": 154,
                    "bookmaker": "draftkings",
                },
                {
                    "season": 2026,
                    "week": 1,
                    "gameday": "2026-09-10",
                    "away_team": "SF",
                    "home_team": "SEA",
                    "spread_line": -3.0,
                    "total_line": 45.0,
                    "home_moneyline": -170,
                    "away_moneyline": 150,
                    "bookmaker": "fanduel",
                },
            ]
        ),
    )
    result = live_odds_board(mem, 2026, 1, "draftkings")
    assert len(result.frame) == 1
    assert result.frame.iloc[0]["spread_line"] == -3.5


def test_live_odds_empty_reason(mem):
    result = live_odds_board(mem, 2026, 1, "draftkings")
    assert result.reason == "no_live_odds"
    assert result.frame.empty


def test_latest_picks_one_snapshot_ensemble_first(mem):
    register_table(
        mem,
        "game_predictions",
        pd.DataFrame(
            [
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "2026-08-01T00:00:00",
                    "gameday": "2026-09-10",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "ensemble",
                    "spread_pick": "SEA",
                    "spread_confidence": 0.61,
                    "total_pick": "under",
                    "total_confidence": 0.52,
                    "proj_home_score": 24.0,
                    "proj_away_score": 20.0,
                },
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "2026-08-01T00:00:00",
                    "gameday": "2026-09-10",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "elo",
                    "spread_pick": "SF",
                    "spread_confidence": 0.51,
                    "total_pick": "over",
                    "total_confidence": 0.50,
                    "proj_home_score": 22.0,
                    "proj_away_score": 21.0,
                },
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "2026-07-01T00:00:00",
                    "gameday": "2026-09-10",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "ensemble",
                    "spread_pick": "SF",
                    "spread_confidence": 0.90,
                    "total_pick": "over",
                    "total_confidence": 0.90,
                    "proj_home_score": 1.0,
                    "proj_away_score": 1.0,
                },
            ]
        ),
    )
    result = latest_picks(mem, 2026, 1)
    assert list(result.frame["model_id"]) == ["ensemble", "elo"]
    assert result.frame.iloc[0]["spread_pick"] == "SEA"


def test_model_grades_separate_push_filters(mem):
    register_table(
        mem,
        "prediction_grades",
        pd.DataFrame(
            [
                {
                    "season": 2025,
                    "week": 1,
                    "model_id": "ensemble",
                    "spread_correct": True,
                    "spread_push": False,
                    "total_correct": False,
                    "total_push": True,
                },
                {
                    "season": 2025,
                    "week": 2,
                    "model_id": "ensemble",
                    "spread_correct": False,
                    "spread_push": True,
                    "total_correct": True,
                    "total_push": False,
                },
            ]
        ),
    )
    result = model_grades(mem, 2025)
    row = result.frame.iloc[0]
    assert row["model_id"] == "ensemble"
    assert row["ats"] == 1.0
    assert row["ou"] == 1.0
    assert int(row["n_spread"]) == 1
    assert int(row["n_total"]) == 1
