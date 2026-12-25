"""Run the local multi-model prediction engine against DuckDB data."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import pandas as pd

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from api.download_nfelo import download_nfelo
from predictions.models import MODEL_IDS, ModelRunContext, run_all_models
from predictions.models.common import ModelConfig
from predictions.nfelo import select_nfelo_ratings
from predictions.simulation import (
    SimulationConfig,
    combine_pbp_seasons,
    compute_team_scoring_profiles,
    filter_schedule_game_types,
    infer_next_week,
    list_reg_weeks_with_odds,
    new_prediction_run_id,
    prepare_odds_for_simulation,
    prepare_prediction_log,
    prepare_schedule_for_grading,
)
from predictions.store import (
    NFELO_RATINGS_PATH,
    PREDICTIONS_PATH,
    append_parquet,
    load_context,
    merge_schedule_onto_odds,
    refresh_prediction_views,
    save_prediction_csv,
)


def _parse_models(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return MODEL_IDS
    ids = tuple(part.strip() for part in raw.split(",") if part.strip())
    unknown = [mid for mid in ids if mid not in MODEL_IDS]
    if unknown:
        raise SystemExit(f"Unknown model_id(s): {unknown}. Choose from {MODEL_IDS}")
    return ids


def _odds_frame(
    ctx: dict[str, pd.DataFrame],
    *,
    season: int,
    preferred_bookmaker: str,
) -> pd.DataFrame:
    live = ctx["live_odds"]
    closing = ctx["closing_lines"]
    if not live.empty and live["season"].eq(season).any():
        source = live
    else:
        source = closing
    if source.empty:
        raise SystemExit("No live or closing odds available. Run python -m weekly.update first.")

    odds = prepare_odds_for_simulation(source, preferred_bookmaker=preferred_bookmaker)
    if "season" in odds.columns:
        odds = odds[odds["season"] == season].copy()
    schedule = filter_schedule_game_types(ctx["dim_game"])
    schedule = schedule[schedule["season"] == season].copy()
    return merge_schedule_onto_odds(odds, schedule)


def _pbp_for_season(pbp: pd.DataFrame, prior_season: int, current_season: int | None) -> pd.DataFrame:
    return combine_pbp_seasons(
        pbp,
        pbp,
        prior_season=prior_season,
        current_season=current_season,
    )


def _print_picks(picks: pd.DataFrame) -> None:
    if picks.empty:
        print("No picks produced.")
        return
    show = picks.copy()
    if "model_id" in show.columns:
        show = show[show["model_id"] == "ensemble"] if (show["model_id"] == "ensemble").any() else show
        if show.empty:
            show = picks
    cols = [
        c
        for c in (
            "model_id",
            "gameday",
            "away_abbr",
            "home_abbr",
            "spread_pick",
            "spread_confidence",
            "home_spread",
            "total_pick",
            "total_confidence",
            "total_line",
            "proj_home_score",
            "proj_away_score",
        )
        if c in show.columns
    ]
    print(show[cols].to_string(index=False))


def run_week(
    *,
    season: int,
    week: int | None,
    prior_season: int,
    current_pbp_season: int | None,
    models: tuple[str, ...],
    preferred_bookmaker: str,
    config: SimulationConfig,
    use_nfelo: bool,
    include_completed: bool,
) -> pd.DataFrame:
    ctx = load_context()
    schedule = filter_schedule_game_types(ctx["dim_game"])
    schedule = schedule[schedule["season"] == season].copy()
    if schedule.empty:
        raise SystemExit(f"No schedule rows for season {season}")

    if week is None:
        week = infer_next_week(schedule, season=season)
    if week is None:
        raise SystemExit("No unplayed week found. Pass --week explicitly.")

    pbp = _pbp_for_season(ctx["fact_play"], prior_season, current_pbp_season)
    if pbp.empty:
        raise SystemExit(
            f"No play-by-play for seasons {prior_season}/{current_pbp_season}. "
            "2026 PBP is not published yet; default prior season is 2025."
        )

    odds = _odds_frame(ctx, season=season, preferred_bookmaker=preferred_bookmaker)
    profiles = compute_team_scoring_profiles(pbp)

    nfelo_ratings = pd.DataFrame()
    nfelo_games = pd.DataFrame()
    if use_nfelo:
        if ctx["nfelo_ratings"].empty:
            print("nfelo ratings missing; downloading...")
            download_nfelo()
            ctx = load_context()
        nfelo_ratings = select_nfelo_ratings(ctx["nfelo_ratings"], season=season, week=week)
        nfelo_games = ctx["nfelo_games"]

    model_ctx = ModelRunContext(
        odds_games=odds,
        profiles=profiles,
        week=week,
        schedule=schedule,
        pbp=pbp,
        training_odds=prepare_odds_for_simulation(ctx["closing_lines"])
        if not ctx["closing_lines"].empty
        else odds,
        config=ModelConfig(
            pick_threshold=config.pick_threshold,
            home_field_advantage=config.home_field_advantage,
            random_seed=config.random_seed,
        ),
        simulation_config=config,
        nfelo_ratings=nfelo_ratings,
        nfelo_games=nfelo_games,
        include_completed=include_completed,
    )
    picks = run_all_models(model_ctx, model_ids=models)
    logged = prepare_prediction_log(
        picks,
        season=season,
        pbp_season=prior_season,
        prediction_run_id=new_prediction_run_id(),
        config=config,
    )
    if logged.empty:
        print(f"No picks for season {season} week {week}.")
        return logged

    append_parquet(PREDICTIONS_PATH, logged)
    csv_path = save_prediction_csv(logged)
    refresh_prediction_views()
    print(f"Season {season} week {week}: {len(logged):,} prediction rows ({len(models)} models)")
    if csv_path is not None:
        print(f"Wrote {csv_path}")
    _print_picks(logged)
    return logged


def run_backtest(
    *,
    season: int,
    start_week: int,
    end_week: int,
    models: tuple[str, ...],
    config: SimulationConfig,
    use_nfelo: bool,
) -> None:
    ctx = load_context()
    prior_season = season - 1
    schedule = filter_schedule_game_types(ctx["dim_game"])
    schedule = schedule[schedule["season"] == season].copy()
    odds = prepare_odds_for_simulation(ctx["closing_lines"], preferred_bookmaker="nflverse")
    odds = odds[odds["season"] == season].copy() if "season" in odds.columns else odds
    odds = merge_schedule_onto_odds(odds, schedule)
    weeks = list_reg_weeks_with_odds(odds, schedule, season=season, start_week=start_week, end_week=end_week)
    if not weeks:
        raise SystemExit(f"No REG weeks with closing lines for {season} in {start_week}-{end_week}")

    pbp = _pbp_for_season(ctx["fact_play"], prior_season, None)
    profiles = compute_team_scoring_profiles(pbp)
    if profiles.empty:
        raise SystemExit(f"No PBP profiles from {prior_season}")

    if use_nfelo and ctx["nfelo_ratings"].empty:
        print("nfelo ratings missing; downloading...")
        download_nfelo()
        ctx = load_context()

    print(f"Backtesting {season} weeks {weeks[0]}-{weeks[-1]} with {prior_season} PBP")
    logged_weeks: list[pd.DataFrame] = []
    for week in weeks:
        nfelo_ratings = (
            select_nfelo_ratings(ctx["nfelo_ratings"], season=season, week=week)
            if use_nfelo
            else pd.DataFrame()
        )
        nfelo_games = ctx["nfelo_games"] if use_nfelo else pd.DataFrame()
        model_ctx = ModelRunContext(
            odds_games=odds,
            profiles=profiles,
            week=week,
            schedule=schedule,
            pbp=pbp,
            training_odds=odds,
            config=ModelConfig(
                pick_threshold=config.pick_threshold,
                home_field_advantage=config.home_field_advantage,
                random_seed=config.random_seed,
            ),
            simulation_config=config,
            nfelo_ratings=nfelo_ratings,
            nfelo_games=nfelo_games,
            include_completed=True,
        )
        picks = run_all_models(model_ctx, model_ids=models)
        logged = prepare_prediction_log(
            picks,
            season=season,
            pbp_season=prior_season,
            prediction_run_id=new_prediction_run_id(),
            config=config,
        )
        append_parquet(PREDICTIONS_PATH, logged)
        if not logged.empty:
            logged_weeks.append(logged)
        print(f"  week {week}: {len(logged):,} rows")

    refresh_prediction_views()
    if logged_weeks:
        csv_path = save_prediction_csv(pd.concat(logged_weeks, ignore_index=True))
        if csv_path is not None:
            print(f"Wrote {csv_path}")
    print(f"Backtest written to {PREDICTIONS_PATH}")
    print("Grade with: python -m weekly.grade --season", season)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, default=None, help="Schedule/odds season (default: current NFL year)")
    parser.add_argument("--week", type=int, default=None, help="Week to predict (default: next unplayed)")
    parser.add_argument("--pbp-season", type=int, default=None, help="Prior-season PBP (default: season-1)")
    parser.add_argument("--models", default=None, help="Comma-separated model ids")
    parser.add_argument("--bookmaker", default="draftkings")
    parser.add_argument("--n-simulations", type=int, default=10_000)
    parser.add_argument("--market-blend", type=float, default=0.35)
    parser.add_argument("--nfelo-blend", type=float, default=0.30)
    parser.add_argument("--no-nfelo", action="store_true")
    parser.add_argument("--pick-threshold", type=float, default=0.55)
    parser.add_argument("--include-completed", action="store_true")
    parser.add_argument("--backtest", type=int, default=None, help="Replay a completed REG season")
    parser.add_argument("--start-week", type=int, default=1)
    parser.add_argument("--end-week", type=int, default=18)
    args = parser.parse_args()

    models = _parse_models(args.models)
    config = SimulationConfig(
        n_simulations=args.n_simulations,
        market_blend=args.market_blend,
        nfelo_blend=0.0 if args.no_nfelo else args.nfelo_blend,
        pick_threshold=args.pick_threshold,
    )

    if args.backtest is not None:
        run_backtest(
            season=args.backtest,
            start_week=args.start_week,
            end_week=args.end_week,
            models=models,
            config=config,
            use_nfelo=not args.no_nfelo,
        )
        return 0

    season = args.season or date.today().year
    prior = args.pbp_season or max(season - 1, 1999)
    current_pbp = season if season < date.today().year or season <= 2025 else None
    # 2026 PBP is unpublished as of Aug 2026; keep current season only when files exist.
    from common import PBP_DIR

    if (PBP_DIR / f"play_by_play_{season}.parquet").exists():
        current_pbp = season
    else:
        current_pbp = None

    run_week(
        season=season,
        week=args.week,
        prior_season=prior,
        current_pbp_season=current_pbp,
        models=models,
        preferred_bookmaker=args.bookmaker,
        config=config,
        use_nfelo=not args.no_nfelo,
        include_completed=args.include_completed,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
