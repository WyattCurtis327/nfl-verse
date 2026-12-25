import pandas as pd
import pytest

from predictions.models.common import MODEL_IDS
from predictions.models.ensemble import DEFAULT_ENSEMBLE_WEIGHTS
from predictions.simulation import (
    DEFAULT_MARKET_BLEND,
    DEFAULT_NFELO_BLEND,
    DEFAULT_PICK_THRESHOLD,
)
from predictions.walkforward import (
    BASE_MODEL_IDS,
    THRESHOLD_CANDIDATES,
    WalkforwardSettings,
    count_plays,
    cut_prior_history,
    empirical_weights_from_grades,
    ensemble_grade_count,
    list_walkforward_weeks,
    nfelo_available_for_week,
    replay_threshold,
    shrink_weights,
    shrinkage_lambda,
    update_adapted_settings,
)


def test_cut_prior_history_keeps_prior_season_and_earlier_weeks():
    frame = pd.DataFrame(
        [
            {"game_id": "2024_18_A", "season": 2024, "week": 18, "game_type": "REG"},
            {"game_id": "2025_01_A", "season": 2025, "week": 1, "game_type": "REG"},
            {"game_id": "2025_04_A", "season": 2025, "week": 4, "game_type": "REG"},
            {"game_id": "2025_05_A", "season": 2025, "week": 5, "game_type": "REG"},
            {"game_id": "2025_06_A", "season": 2025, "week": 6, "game_type": "REG"},
            {"game_id": "2025_00_PRE", "season": 2025, "week": 0, "game_type": "PRE"},
        ]
    )
    cut = cut_prior_history(frame, season=2025, week=5)
    assert set(cut["game_id"]) == {"2024_18_A", "2025_01_A", "2025_04_A"}


def test_list_walkforward_weeks_includes_postseason():
    schedule = pd.DataFrame(
        [
            {"season": 2025, "week": 18, "game_type": "REG", "game_id": "r18"},
            {"season": 2025, "week": 19, "game_type": "WC", "game_id": "wc"},
            {"season": 2025, "week": 20, "game_type": "DIV", "game_id": "div"},
            {"season": 2025, "week": 1, "game_type": "PRE", "game_id": "pre"},
        ]
    )
    odds = pd.DataFrame(
        [
            {"season": 2025, "week": 18, "game_id": "r18"},
            {"season": 2025, "week": 19, "game_id": "wc"},
            {"season": 2025, "week": 20, "game_id": "div"},
        ]
    )
    weeks = list_walkforward_weeks(odds, schedule, season=2025)
    assert weeks == [18, 19, 20]


def test_list_walkforward_weeks_skips_weeks_without_odds():
    schedule = pd.DataFrame(
        [
            {"season": 2025, "week": 1, "game_type": "REG", "game_id": "g1"},
            {"season": 2025, "week": 2, "game_type": "REG", "game_id": "g2"},
        ]
    )
    odds = pd.DataFrame([{"season": 2025, "week": 1, "game_id": "g1"}])
    assert list_walkforward_weeks(odds, schedule, season=2025) == [1]


def test_week_one_adapted_settings_equal_frozen_defaults():
    frozen = WalkforwardSettings.frozen_defaults()
    adapted = WalkforwardSettings.frozen_defaults()
    assert adapted == frozen
    assert adapted.weights == dict(DEFAULT_ENSEMBLE_WEIGHTS)
    assert adapted.pick_threshold == DEFAULT_PICK_THRESHOLD
    assert adapted.market_blend == DEFAULT_MARKET_BLEND
    assert adapted.nfelo_blend == DEFAULT_NFELO_BLEND


def test_shrinkage_lambda_is_zero_without_grades_and_point_two_after_sixteen():
    # Week 1 has no prior ensemble grades, so the λ logged for settings used that week is 0.
    assert shrinkage_lambda(0) == 0.0
    assert shrinkage_lambda(16, prior_strength=64) == 16 / 80


def test_nfelo_available_for_week_requires_exact_season_week():
    ratings = pd.DataFrame(
        [
            {"team": "NE", "season": 2025, "week": 1, "nfelo": 1500},
            {"team": "NE", "season": 2025, "week": 3, "nfelo": 1510},
        ]
    )
    assert nfelo_available_for_week(ratings, season=2025, week=1) is True
    assert nfelo_available_for_week(ratings, season=2025, week=2) is False


def _model_grades(model_id: str, correct: list[bool]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "model_id": model_id,
                "game_id": f"g{i}",
                "spread_correct": hit,
                "spread_push": False,
                "track": "adapted",
            }
            for i, hit in enumerate(correct)
        ]
    )


def test_poisson_perfect_week_raises_weight_but_stays_below_half():
    base = [mid for mid in MODEL_IDS if mid != "ensemble"]
    frames = []
    for mid in base:
        hits = [True] * 16 if mid == "poisson" else [True] * 8 + [False] * 8
        frames.append(_model_grades(mid, hits))
    frames.append(
        pd.DataFrame(
            [
                {
                    "model_id": "ensemble",
                    "game_id": f"g{i}",
                    "spread_correct": True,
                    "spread_push": False,
                    "track": "adapted",
                }
                for i in range(16)
            ]
        )
    )
    grades = pd.concat(frames, ignore_index=True)
    defaults = WalkforwardSettings.frozen_defaults()
    updated = update_adapted_settings(defaults, picks=pd.DataFrame(), grades=grades)
    assert updated.weights["poisson"] > defaults.weights["poisson"]
    assert updated.weights["poisson"] < 0.50
    assert abs(sum(updated.weights.values()) - 1.0) < 1e-9
    assert set(updated.weights) == set(BASE_MODEL_IDS)


def test_update_ignores_frozen_track_grades_when_track_present():
    frozen_poisson = _model_grades("poisson", [False] * 16)
    frozen_poisson["track"] = "frozen"
    frozen_ensemble = _model_grades("ensemble", [False] * 16)
    frozen_ensemble["track"] = "frozen"
    adapted_frames = []
    for mid in BASE_MODEL_IDS:
        hits = [True] * 16 if mid == "poisson" else [True] * 8 + [False] * 8
        adapted_frames.append(_model_grades(mid, hits))
    adapted_frames.append(
        pd.DataFrame(
            [
                {
                    "model_id": "ensemble",
                    "game_id": f"g{i}",
                    "spread_correct": True,
                    "spread_push": False,
                    "track": "adapted",
                }
                for i in range(16)
            ]
        )
    )
    grades = pd.concat([frozen_poisson, frozen_ensemble, *adapted_frames], ignore_index=True)
    defaults = WalkforwardSettings.frozen_defaults()
    mixed = update_adapted_settings(defaults, picks=pd.DataFrame(), grades=grades)
    adapted_only = update_adapted_settings(
        defaults,
        picks=pd.DataFrame(),
        grades=grades[grades["track"] == "adapted"],
    )
    assert mixed.weights["poisson"] == adapted_only.weights["poisson"]
    assert ensemble_grade_count(grades) == 16


def test_high_threshold_marks_fewer_plays_than_low_threshold():
    picks = pd.DataFrame(
        [
            {
                "prediction_id": f"p{i}",
                "model_id": "ensemble",
                "track": "adapted",
                "away_cover_pct": 0.51 + i * 0.02,
                "home_cover_pct": 0.49 - i * 0.02,
            }
            for i in range(10)
        ]
    )
    grades = pd.DataFrame(
        [
            {
                "prediction_id": f"p{i}",
                "model_id": "ensemble",
                "track": "adapted",
                "spread_correct": True,
                "spread_push": False,
            }
            for i in range(10)
        ]
    )
    low = count_plays(picks, threshold=0.50)
    high = count_plays(picks, threshold=0.60)
    assert high < low
    chosen = replay_threshold(picks, grades)
    assert chosen in THRESHOLD_CANDIDATES


def test_replay_threshold_ignores_frozen_track_when_track_present():
    def cover_grid(track: str, prefix: str) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "prediction_id": f"{prefix}{i}",
                    "model_id": "ensemble",
                    "track": track,
                    "away_cover_pct": 0.51 + i * 0.02,
                    "home_cover_pct": 0.49 - i * 0.02,
                }
                for i in range(5)
            ]
        )

    adapted_picks = cover_grid("adapted", "a")
    frozen_picks = cover_grid("frozen", "f")
    adapted_grades = pd.DataFrame(
        [
            {
                "prediction_id": f"a{i}",
                "model_id": "ensemble",
                "track": "adapted",
                "spread_correct": True,
                "spread_push": False,
            }
            for i in range(5)
        ]
    )
    frozen_grades = pd.DataFrame(
        [
            {
                "prediction_id": f"f{i}",
                "model_id": "ensemble",
                "track": "frozen",
                "spread_correct": False,
                "spread_push": False,
            }
            for i in range(5)
        ]
    )
    mixed_picks = pd.concat([adapted_picks, frozen_picks], ignore_index=True)
    mixed_grades = pd.concat([adapted_grades, frozen_grades], ignore_index=True)
    assert replay_threshold(mixed_picks, mixed_grades) == replay_threshold(
        adapted_picks, adapted_grades
    )


from predictions.walkforward import select_empirical_blends


def test_select_empirical_blends_picks_highest_ats_and_breaks_ties_toward_default():
    scored = {
        (0.20, 0.15): 0.50,
        (0.35, 0.30): 0.55,
        (0.50, 0.45): 0.55,
    }
    assert select_empirical_blends(scored) == (0.35, 0.30)

    scored_clear = {
        (0.20, 0.15): 0.61,
        (0.35, 0.30): 0.52,
        (0.50, 0.45): 0.40,
    }
    assert select_empirical_blends(scored_clear) == (0.20, 0.15)


def test_update_does_not_mutate_frozen_defaults():
    frozen = WalkforwardSettings.frozen_defaults()
    snapshot = WalkforwardSettings(
        weights=dict(frozen.weights),
        pick_threshold=frozen.pick_threshold,
        market_blend=frozen.market_blend,
        nfelo_blend=frozen.nfelo_blend,
    )
    picks = pd.DataFrame(
        [
            {
                "prediction_id": f"p{i}",
                "model_id": "ensemble",
                "track": "adapted",
                "away_cover_pct": 0.70,
                "home_cover_pct": 0.30,
            }
            for i in range(16)
        ]
    )
    grades = pd.concat(
        [
            _model_grades(mid, [True] * 16)
            for mid in BASE_MODEL_IDS
        ]
        + [
            pd.DataFrame(
                [
                    {
                        "prediction_id": f"p{i}",
                        "model_id": "ensemble",
                        "game_id": f"g{i}",
                        "spread_correct": True,
                        "spread_push": False,
                        "track": "adapted",
                    }
                    for i in range(16)
                ]
            )
        ],
        ignore_index=True,
    )
    updated = update_adapted_settings(
        frozen,
        picks=picks,
        grades=grades,
        empirical_blends=(0.50, 0.45),
    )
    assert WalkforwardSettings.frozen_defaults() == snapshot
    lam = 16 / 80
    empirical_t = replay_threshold(picks, grades)
    assert updated.pick_threshold == pytest.approx((1 - lam) * frozen.pick_threshold + lam * empirical_t)
    assert updated.market_blend == pytest.approx((1 - lam) * frozen.market_blend + lam * 0.50)
    assert updated.nfelo_blend == pytest.approx((1 - lam) * frozen.nfelo_blend + lam * 0.45)


from predictions.walkforward import all_game_ats, format_walkforward_report


def test_report_includes_headline_per_model_weights_and_final_knobs():
    grades = pd.DataFrame(
        [
            {
                "track": "frozen",
                "model_id": "ensemble",
                "week": 1,
                "spread_correct": True,
                "spread_push": False,
                "total_correct": False,
                "total_push": False,
            },
            {
                "track": "adapted",
                "model_id": "ensemble",
                "week": 1,
                "spread_correct": False,
                "spread_push": False,
                "total_correct": True,
                "total_push": False,
            },
            {
                "track": "adapted",
                "model_id": "poisson",
                "week": 1,
                "spread_correct": True,
                "spread_push": False,
                "total_correct": True,
                "total_push": False,
            },
        ]
    )
    week_log = [
        {
            "week": 1,
            "lambda": 0.0,
            "frozen_ats": 1.0,
            "adapted_ats": 0.0,
            "play_ats": None,
            "plays": 0,
            "weights": WalkforwardSettings.frozen_defaults().weights,
            "pick_threshold": 0.55,
            "market_blend": 0.35,
            "nfelo_blend": 0.30,
        }
    ]
    final = WalkforwardSettings.frozen_defaults()
    text = format_walkforward_report(grades, week_log=week_log, final_settings=final)
    assert "frozen" in text.lower()
    assert "adapted" in text.lower()
    assert "poisson" in text
    assert "week 1" in text.lower() or "w1" in text.lower() or " 1 " in text
    assert "0.55" in text
    assert "monte_carlo" in text
    ats, hits, n = all_game_ats(grades[grades["track"] == "frozen"])
    assert ats == 1.0
    assert hits == 1
    assert n == 1


from predictions.store import GRADES_PATH, PREDICTIONS_PATH
from predictions.walkforward import walkforward_grades_path, walkforward_predictions_path


def test_walkforward_paths_are_not_the_live_board():
    preds = walkforward_predictions_path(2025)
    grades = walkforward_grades_path(2025)
    assert preds.name == "walkforward_2025.parquet"
    assert grades.name == "walkforward_2025_grades.parquet"
    assert preds != PREDICTIONS_PATH
    assert grades != GRADES_PATH


from predictions.walkforward import play_ats, stamp_track


def test_stamp_track_adds_track_and_knobs():
    picks = pd.DataFrame([{"game_id": "g1", "model_id": "ensemble"}])
    settings = WalkforwardSettings.frozen_defaults()
    stamped = stamp_track(picks, track="frozen", settings=settings)
    assert stamped.iloc[0]["track"] == "frozen"
    assert stamped.iloc[0]["pick_threshold"] == settings.pick_threshold
    assert stamped.iloc[0]["weight_poisson"] == settings.weights["poisson"]


def test_play_ats_uses_threshold_as_filter():
    picks = pd.DataFrame(
        [
            {
                "prediction_id": "a",
                "model_id": "ensemble",
                "away_cover_pct": 0.70,
                "home_cover_pct": 0.30,
            },
            {
                "prediction_id": "b",
                "model_id": "ensemble",
                "away_cover_pct": 0.51,
                "home_cover_pct": 0.49,
            },
        ]
    )
    grades = pd.DataFrame(
        [
            {"prediction_id": "a", "spread_correct": True, "spread_push": False},
            {"prediction_id": "b", "spread_correct": False, "spread_push": False},
        ]
    )
    ats, hits, n = play_ats(picks, grades, threshold=0.60)
    assert n == 1
    assert hits == 1
    assert ats == 1.0


import weekly.walkforward as walkforward_cli


def test_run_walkforward_exits_when_no_weeks(monkeypatch):
    monkeypatch.setattr(
        walkforward_cli,
        "load_context",
        lambda: {
            "fact_play": pd.DataFrame(),
            "dim_game": pd.DataFrame(columns=["season", "week", "game_type", "game_id", "home_score", "away_score"]),
            "closing_lines": pd.DataFrame(),
            "nfelo_ratings": pd.DataFrame(),
            "nfelo_games": pd.DataFrame(),
        },
    )
    try:
        walkforward_cli.run_walkforward(season=2025, start_week=1, end_week=22, n_simulations=100, prior_strength=64)
        raised = False
    except SystemExit as exc:
        raised = True
        assert "No REG/postseason weeks" in str(exc)
    assert raised


from predictions.simulation import grade_predictions, prepare_schedule_for_grading
from predictions.walkforward import attach_track, stamp_track


def test_attach_track_survives_grading():
    settings = WalkforwardSettings.frozen_defaults()
    picks = stamp_track(
        pd.DataFrame(
            [
                {
                    "prediction_id": "r1:ensemble:g1",
                    "model_id": "ensemble",
                    "game_id": "g1",
                    "week": 1,
                    "away_abbr": "NE",
                    "home_abbr": "SEA",
                    "spread_pick": "SEA",
                    "total_pick": "OVER",
                    "away_spread": 3.5,
                    "home_spread": -3.5,
                    "total_line": 44.5,
                    "spread_confidence": 0.6,
                    "total_confidence": 0.55,
                    "proj_away_score": 20.0,
                    "proj_home_score": 25.0,
                    "proj_total": 45.0,
                }
            ]
        ),
        track="adapted",
        settings=settings,
    )
    schedule = prepare_schedule_for_grading(
        pd.DataFrame(
            [
                {
                    "game_id": "g1",
                    "home_team": "SEA",
                    "away_team": "NE",
                    "home_score": 24.0,
                    "away_score": 20.0,
                    "spread_line": -3.5,
                    "total_line": 44.5,
                }
            ]
        )
    )
    graded = grade_predictions(picks, schedule)
    graded = attach_track(graded, picks)
    assert not graded.empty
    assert graded.iloc[0]["track"] == "adapted"

