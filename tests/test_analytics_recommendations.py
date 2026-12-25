import pandas as pd

from analytics.recommendations import build_plays, flags_for_slate, rank_units
from predictions.simulation import DEFAULT_PICK_THRESHOLD
from tests.warehouse import register_table


def test_play_includes_055_excludes_054(mem):
    register_table(
        mem,
        "fact_game_prediction",
        pd.DataFrame(
            [
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "t1",
                    "game_id": "g1",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "ensemble",
                    "spread_pick": "SEA",
                    "spread_confidence": 0.55,
                    "total_pick": "under",
                    "total_confidence": 0.54,
                    "home_spread": -3.5,
                    "total_line": 44.5,
                },
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "t1",
                    "game_id": "g1",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "elo",
                    "spread_pick": "SEA",
                    "spread_confidence": 0.60,
                    "total_pick": "under",
                    "total_confidence": 0.51,
                    "home_spread": -3.5,
                    "total_line": 44.5,
                },
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "t1",
                    "game_id": "g1",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "poisson",
                    "spread_pick": "SF",
                    "spread_confidence": 0.56,
                    "total_pick": "over",
                    "total_confidence": 0.56,
                    "home_spread": -3.5,
                    "total_line": 44.5,
                },
            ]
        ),
    )
    result = build_plays(mem, 2026, 1, threshold=DEFAULT_PICK_THRESHOLD)
    markets = {row["market"]: row for row in result["plays"]}
    assert "spread" in markets
    assert "total" not in markets
    assert markets["spread"]["pick"] == "SEA"
    assert markets["spread"]["confidence"] == 0.55
    assert markets["spread"]["models_agree"] == 1
    assert markets["spread"]["n_base_models"] == 2
    assert markets["spread"]["game"] == "SF@SEA"
    assert markets["spread"]["line"] == -3.5


def test_plays_missing_ensemble(mem):
    register_table(
        mem,
        "fact_game_prediction",
        pd.DataFrame(
            [
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "t1",
                    "game_id": "g1",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "elo",
                    "spread_pick": "SEA",
                    "spread_confidence": 0.9,
                    "total_pick": "under",
                    "total_confidence": 0.9,
                    "home_spread": -1,
                    "total_line": 40,
                }
            ]
        ),
    )
    result = build_plays(mem, 2026, 1)
    assert result["plays"] == []
    assert result["reason"] == "no_ensemble_picks"


def _ranked_ten() -> pd.DataFrame:
    teams = [f"T{i:02d}" for i in range(1, 11)]
    return pd.DataFrame(
        {
            "team": teams,
            "off_epa_per_play": [0.2 - i * 0.02 for i in range(10)],
            "def_epa_per_play": [-0.2 + i * 0.02 for i in range(10)],
            "net_epa": [0.4 - i * 0.04 for i in range(10)],
            "ppg": [30 - i for i in range(10)],
            "papg": [14 + i for i in range(10)],
        }
    )


def test_offense_vs_weak_defense_flag():
    ranked = rank_units(_ranked_ten())
    games = pd.DataFrame([{"away_team": "T01", "home_team": "T10"}])
    flags = flags_for_slate(ranked, games)
    kinds = {(f["team"], f["kind"]) for f in flags}
    assert ("T01", "offense_vs_weak_defense") in kinds
    assert any("T01" in f["text"] and "T10" in f["text"] for f in flags)


def test_midpack_no_flags():
    ranked = rank_units(_ranked_ten())
    games = pd.DataFrame([{"away_team": "T06", "home_team": "T07"}])
    flags = flags_for_slate(ranked, games)
    assert flags == []


def test_at_most_two_flags_per_team_per_game():
    ranked = rank_units(_ranked_ten())
    games = pd.DataFrame([{"away_team": "T01", "home_team": "T10"}])
    flags = flags_for_slate(ranked, games)
    for team in ("T01", "T10"):
        assert sum(1 for f in flags if f["team"] == team) <= 2
