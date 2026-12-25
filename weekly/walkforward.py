"""Walk a completed season week by week: prior history only, grade, shrink, compare to frozen defaults."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from predictions.models import MODEL_IDS, ModelRunContext, run_all_models, run_model
from predictions.models.common import ModelConfig
from predictions.nfelo import select_nfelo_ratings
from predictions.simulation import (
    SimulationConfig,
    compute_team_scoring_profiles,
    filter_schedule_game_types,
    grade_predictions,
    new_prediction_run_id,
    prepare_odds_for_simulation,
    prepare_prediction_log,
    prepare_schedule_for_grading,
)
from predictions.store import (
    load_context,
    merge_schedule_onto_odds,
    save_prediction_csv,
)
from predictions.walkforward import (
    BLEND_SEARCH_SIMULATIONS,
    DEFAULT_PRIOR_STRENGTH,
    MARKET_BLEND_CANDIDATES,
    NFELO_BLEND_CANDIDATES,
    WalkforwardSettings,
    all_game_ats,
    attach_track,
    cut_prior_history,
    ensemble_grade_count,
    format_walkforward_report,
    list_walkforward_weeks,
    nfelo_available_for_week,
    play_ats,
    select_empirical_blends,
    shrinkage_lambda,
    stamp_track,
    update_adapted_settings,
    walkforward_grades_path,
    walkforward_predictions_path,
)


def _prepare_season_odds(ctx: dict[str, pd.DataFrame], season: int) -> pd.DataFrame:
    schedule = filter_schedule_game_types(ctx["dim_game"])
    odds = prepare_odds_for_simulation(ctx["closing_lines"], preferred_bookmaker="nflverse")
    return merge_schedule_onto_odds(odds, schedule)


def _run_track(
    *,
    track: str,
    settings: WalkforwardSettings,
    week: int,
    season: int,
    week_odds: pd.DataFrame,
    hist_pbp: pd.DataFrame,
    hist_odds: pd.DataFrame,
    schedule: pd.DataFrame,
    profiles: pd.DataFrame,
    nfelo_ratings: pd.DataFrame,
    nfelo_games: pd.DataFrame,
    n_simulations: int,
    nfelo_blend_override: float | None,
) -> pd.DataFrame:
    nfelo_blend = settings.nfelo_blend if nfelo_blend_override is None else nfelo_blend_override
    sim_cfg = SimulationConfig(
        n_simulations=n_simulations,
        market_blend=settings.market_blend,
        nfelo_blend=nfelo_blend,
        pick_threshold=settings.pick_threshold,
    )
    model_ctx = ModelRunContext(
        odds_games=week_odds,
        profiles=profiles,
        week=week,
        schedule=schedule,
        pbp=hist_pbp,
        training_odds=hist_odds,
        config=ModelConfig(
            pick_threshold=settings.pick_threshold,
            home_field_advantage=sim_cfg.home_field_advantage,
            random_seed=sim_cfg.random_seed,
        ),
        simulation_config=sim_cfg,
        nfelo_ratings=nfelo_ratings,
        nfelo_games=nfelo_games,
        include_completed=True,
        ensemble_weights=settings.weights,
    )
    picks = run_all_models(model_ctx, model_ids=MODEL_IDS)
    if picks.empty:
        return picks
    logged = prepare_prediction_log(
        picks,
        season=season,
        pbp_season=season - 1,
        prediction_run_id=new_prediction_run_id(),
        config=sim_cfg,
    )
    stamp_settings = settings
    if nfelo_blend_override is not None:
        stamp_settings = WalkforwardSettings(
            weights=settings.weights,
            pick_threshold=settings.pick_threshold,
            market_blend=settings.market_blend,
            nfelo_blend=nfelo_blend_override,
        )
    return stamp_track(logged, track=track, settings=stamp_settings)


def _search_blends(
    *,
    completed_weeks: list[int],
    season: int,
    odds: pd.DataFrame,
    pbp: pd.DataFrame,
    schedule: pd.DataFrame,
    nfelo_all: pd.DataFrame,
    nfelo_games: pd.DataFrame,
) -> tuple[float, float]:
    scored: dict[tuple[float, float], float] = {}
    for market in MARKET_BLEND_CANDIDATES:
        for nfelo_blend in NFELO_BLEND_CANDIDATES:
            parts: list[pd.DataFrame] = []
            for week in completed_weeks:
                hist_pbp = cut_prior_history(pbp, season=season, week=week)
                week_odds = odds[odds["week"] == week] if "week" in odds.columns else odds
                profiles = compute_team_scoring_profiles(hist_pbp)
                ratings = nfelo_all
                if not ratings.empty and {"season", "week"}.issubset(ratings.columns):
                    ratings = ratings[
                        (ratings["season"] < season)
                        | ((ratings["season"] == season) & (ratings["week"] <= week))
                    ]
                if not nfelo_available_for_week(ratings, season=season, week=week):
                    nfelo_ratings = ratings.iloc[0:0]
                else:
                    nfelo_ratings = select_nfelo_ratings(ratings, season=season, week=week)
                sim_cfg = SimulationConfig(
                    n_simulations=BLEND_SEARCH_SIMULATIONS,
                    market_blend=market,
                    nfelo_blend=0.0 if nfelo_ratings.empty else nfelo_blend,
                    pick_threshold=0.55,
                )
                ctx = ModelRunContext(
                    odds_games=week_odds,
                    profiles=profiles,
                    week=week,
                    schedule=schedule,
                    pbp=hist_pbp,
                    training_odds=cut_prior_history(odds, season=season, week=week),
                    config=ModelConfig(pick_threshold=0.55),
                    simulation_config=sim_cfg,
                    nfelo_ratings=nfelo_ratings,
                    nfelo_games=nfelo_games,
                    include_completed=True,
                )
                picks = run_model("monte_carlo", ctx)
                if picks.empty:
                    continue
                logged = prepare_prediction_log(
                    picks,
                    season=season,
                    pbp_season=season - 1,
                    prediction_run_id=new_prediction_run_id(),
                    config=sim_cfg,
                )
                graded = grade_predictions(logged, prepare_schedule_for_grading(schedule))
                if not graded.empty:
                    parts.append(graded)
            combined = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
            ats, _hits, _n = all_game_ats(combined)
            scored[(market, nfelo_blend)] = -1.0 if ats is None else ats
    return select_empirical_blends(scored)


def run_walkforward(
    *,
    season: int,
    start_week: int,
    end_week: int,
    n_simulations: int,
    prior_strength: int,
) -> int:
    ctx = load_context()
    schedule = filter_schedule_game_types(ctx["dim_game"])
    season_sched = schedule[schedule["season"] == season].copy() if "season" in schedule.columns else schedule
    odds = _prepare_season_odds(ctx, season)
    if "season" in odds.columns:
        season_odds = odds[odds["season"] == season].copy()
    else:
        season_odds = odds
    weeks = list_walkforward_weeks(
        season_odds,
        season_sched,
        season=season,
        start_week=start_week,
        end_week=end_week,
    )
    if not weeks:
        raise SystemExit(f"No REG/postseason weeks with closing lines for {season} in {start_week}-{end_week}")

    defaults = WalkforwardSettings.frozen_defaults()
    adapted = defaults
    all_picks: list[pd.DataFrame] = []
    all_grades: list[pd.DataFrame] = []
    week_log: list[dict] = []
    completed_weeks: list[int] = []
    current_lambda = 0.0
    graded_schedule = prepare_schedule_for_grading(season_sched)

    print(f"Walk-forward {season} weeks {weeks[0]}-{weeks[-1]} (frozen vs adapted, k={prior_strength})")
    for week in weeks:
        week_odds = season_odds[season_odds["week"] == week].copy() if "week" in season_odds.columns else season_odds
        if week_odds.empty:
            print(f"  week {week}: skip (no closing lines)")
            continue

        hist_pbp = cut_prior_history(ctx["fact_play"], season=season, week=week)
        hist_odds = cut_prior_history(odds, season=season, week=week)
        profiles = compute_team_scoring_profiles(hist_pbp)
        ratings = ctx["nfelo_ratings"]
        if not ratings.empty and {"season", "week"}.issubset(ratings.columns):
            ratings = ratings[
                (ratings["season"] < season)
                | ((ratings["season"] == season) & (ratings["week"] <= week))
            ]
        if not nfelo_available_for_week(ratings, season=season, week=week):
            nfelo_ratings = ratings.iloc[0:0]
            nfelo_override = 0.0
            print(f"  week {week}: nfelo missing; nfelo_blend=0")
        else:
            nfelo_ratings = select_nfelo_ratings(ratings, season=season, week=week)
            nfelo_override = None

        frozen_picks = _run_track(
            track="frozen",
            settings=defaults,
            week=week,
            season=season,
            week_odds=week_odds,
            hist_pbp=hist_pbp,
            hist_odds=hist_odds,
            schedule=season_sched,
            profiles=profiles,
            nfelo_ratings=nfelo_ratings,
            nfelo_games=ctx["nfelo_games"],
            n_simulations=n_simulations,
            nfelo_blend_override=nfelo_override,
        )
        adapted_picks = _run_track(
            track="adapted",
            settings=adapted,
            week=week,
            season=season,
            week_odds=week_odds,
            hist_pbp=hist_pbp,
            hist_odds=hist_odds,
            schedule=season_sched,
            profiles=profiles,
            nfelo_ratings=nfelo_ratings,
            nfelo_games=ctx["nfelo_games"],
            n_simulations=n_simulations,
            nfelo_blend_override=nfelo_override,
        )
        week_picks = pd.concat(
            [frame for frame in (frozen_picks, adapted_picks) if not frame.empty],
            ignore_index=True,
        )
        if week_picks.empty:
            print(f"  week {week}: no picks")
            continue

        week_grades = grade_predictions(week_picks, graded_schedule)
        week_grades = attach_track(week_grades, week_picks)
        all_picks.append(week_picks)
        if not week_grades.empty:
            all_grades.append(week_grades)

        frozen_ens = week_grades[(week_grades["track"] == "frozen") & (week_grades["model_id"] == "ensemble")] if not week_grades.empty else week_grades
        adapted_ens = week_grades[(week_grades["track"] == "adapted") & (week_grades["model_id"] == "ensemble")] if not week_grades.empty else week_grades
        f_ats, f_hits, f_n = all_game_ats(frozen_ens)
        a_ats, a_hits, a_n = all_game_ats(adapted_ens)
        adapted_week_grades = week_grades[week_grades["track"] == "adapted"] if not week_grades.empty and "track" in week_grades.columns else week_grades
        p_ats, _p_hits, p_n = play_ats(adapted_picks, adapted_week_grades, threshold=adapted.pick_threshold)
        week_log.append(
            {
                "week": week,
                "lambda": current_lambda,
                "frozen_ats": None if f_ats is None else round(f_ats, 4),
                "adapted_ats": None if a_ats is None else round(a_ats, 4),
                "play_ats": p_ats,
                "plays": p_n,
                "weights": dict(adapted.weights),
                "pick_threshold": adapted.pick_threshold,
                "market_blend": adapted.market_blend,
                "nfelo_blend": adapted.nfelo_blend,
            }
        )

        if a_n > 0:
            completed_weeks.append(week)
            empirical_blends = _search_blends(
                completed_weeks=completed_weeks,
                season=season,
                odds=season_odds,
                pbp=ctx["fact_play"],
                schedule=season_sched,
                nfelo_all=ctx["nfelo_ratings"],
                nfelo_games=ctx["nfelo_games"],
            )
            all_adapted_grades = pd.concat(
                [g[g["track"] == "adapted"] for g in all_grades if "track" in g.columns],
                ignore_index=True,
            )
            all_adapted_picks = pd.concat(
                [p[p["track"] == "adapted"] for p in all_picks if "track" in p.columns],
                ignore_index=True,
            )
            adapted = update_adapted_settings(
                adapted,
                picks=all_adapted_picks,
                grades=all_adapted_grades,
                defaults=defaults,
                prior_strength=prior_strength,
                empirical_blends=empirical_blends,
            )
            current_lambda = shrinkage_lambda(
                ensemble_grade_count(all_adapted_grades),
                prior_strength=prior_strength,
            )

        print(
            f"  week {week}: frozen {f_hits}/{f_n} adapted {a_hits}/{a_n} "
            f"rows={len(week_picks):,}"
        )

    if not all_picks:
        raise SystemExit(f"No walk-forward picks produced for {season}")

    picks_out = pd.concat(all_picks, ignore_index=True)
    grades_out = pd.concat(all_grades, ignore_index=True) if all_grades else pd.DataFrame()
    pred_path = walkforward_predictions_path(season)
    grade_path = walkforward_grades_path(season)
    pred_path.parent.mkdir(parents=True, exist_ok=True)
    picks_out.to_parquet(pred_path, index=False)
    if not grades_out.empty:
        grades_out.to_parquet(grade_path, index=False)
    csv_path = save_prediction_csv(picks_out)
    print(f"Wrote {pred_path}")
    if not grades_out.empty:
        print(f"Wrote {grade_path}")
    if csv_path is not None:
        print(f"Wrote {csv_path}")
    print(format_walkforward_report(grades_out, week_log=week_log, final_settings=adapted))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--start-week", type=int, default=1)
    parser.add_argument("--end-week", type=int, default=22)
    parser.add_argument("--n-simulations", type=int, default=10_000)
    parser.add_argument("--prior-strength", type=int, default=DEFAULT_PRIOR_STRENGTH)
    args = parser.parse_args()
    return run_walkforward(
        season=args.season,
        start_week=args.start_week,
        end_week=args.end_week,
        n_simulations=args.n_simulations,
        prior_strength=args.prior_strength,
    )


if __name__ == "__main__":
    sys.exit(main())
