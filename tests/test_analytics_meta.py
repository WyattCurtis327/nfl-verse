# tests/test_analytics_meta.py
import pandas as pd

from analytics.db import WAREHOUSE_VIEWS
from analytics.meta import board_season_week, bookmakers, stats_season, view_inventory, warehouse_meta
from tests.warehouse import register_table


def test_stats_season_is_latest_with_final_scores(mem):
    register_table(
        mem,
        "dim_game",
        pd.DataFrame(
            [
                {"season": 2025, "week": 18, "game_type": "REG", "home_score": 20, "away_score": 17},
                {"season": 2026, "week": 1, "game_type": "REG", "home_score": None, "away_score": None},
                {"season": 2025, "week": 1, "game_type": "PRE", "home_score": 10, "away_score": 7},
            ]
        ),
    )
    assert stats_season(mem) == 2025


def test_board_season_week_uses_max_season_unplayed(mem):
    register_table(
        mem,
        "dim_game",
        pd.DataFrame(
            [
                {
                    "season": 2025,
                    "week": 18,
                    "game_type": "REG",
                    "home_score": 24,
                    "away_score": 20,
                    "home_team": "BUF",
                    "away_team": "MIA",
                },
                {
                    "season": 2026,
                    "week": 1,
                    "game_type": "REG",
                    "home_score": None,
                    "away_score": None,
                    "home_team": "SEA",
                    "away_team": "SF",
                },
                {
                    "season": 2026,
                    "week": 2,
                    "game_type": "REG",
                    "home_score": None,
                    "away_score": None,
                    "home_team": "KC",
                    "away_team": "LAC",
                },
            ]
        ),
    )
    assert board_season_week(mem) == (2026, 1)


def test_bookmakers_sorted(mem):
    register_table(
        mem,
        "fact_game_line",
        pd.DataFrame(
            [
                {"bookmaker": "fanduel", "line_source": "live"},
                {"bookmaker": "draftkings", "line_source": "live"},
            ]
        ),
    )
    assert bookmakers(mem) == ["draftkings", "fanduel"]


def test_view_inventory_missing_is_none(mem):
    register_table(mem, "dim_game", pd.DataFrame([{"season": 2025}]))
    inv = view_inventory(mem)
    assert inv["dim_game"] == 1
    assert inv["fact_play"] is None


def test_warehouse_meta_shape(mem):
    register_table(
        mem,
        "dim_game",
        pd.DataFrame(
            [
                {
                    "season": 2025,
                    "week": 1,
                    "game_type": "REG",
                    "home_score": 21,
                    "away_score": 17,
                    "home_team": "SEA",
                    "away_team": "SF",
                }
            ]
        ),
    )
    meta = warehouse_meta(mem)
    assert meta["stats_season"] == 2025
    assert meta["board_season"] == 2025
    assert meta["board_week"] is None
    assert meta["bookmakers"] == []
    assert meta["views"]["dim_game"] == 1
    assert meta["views"]["fact_play"] is None
    assert set(meta["views"]) == set(WAREHOUSE_VIEWS)
