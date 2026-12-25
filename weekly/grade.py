"""Grade stored predictions against final scores in the local schedule."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from predictions.simulation import (
    filter_schedule_game_types,
    filter_ungraded_predictions,
    grade_predictions,
    infer_latest_completed_week,
    prepare_schedule_for_grading,
    select_latest_predictions_per_game,
    summarize_prediction_accuracy,
)
from predictions.store import GRADES_PATH, append_parquet, load_context, refresh_prediction_views


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, default=None)
    parser.add_argument("--week", type=int, default=None)
    parser.add_argument("--model", default=None, help="Grade one model_id (default: latest per game/model)")
    args = parser.parse_args()

    ctx = load_context()
    if ctx["predictions"].empty:
        raise SystemExit("No predictions found. Run python -m weekly.predict first.")

    schedule = prepare_schedule_for_grading(filter_schedule_game_types(ctx["dim_game"]))
    preds = ctx["predictions"].copy()

    if args.season is not None:
        preds = preds[preds["season"] == args.season]
        schedule = schedule[schedule["season"] == args.season]
    if args.week is not None:
        preds = preds[preds["week"] == args.week]
        schedule = schedule[schedule["week"] == args.week]
    elif args.season is not None:
        week = infer_latest_completed_week(schedule, season=args.season)
        if week is None:
            print(f"No completed week to grade in {args.season}.")
            return 0
        preds = preds[preds["week"] == week]
        print(f"Grading latest completed week: {args.season} w{week}")

    preds = select_latest_predictions_per_game(preds, model_id=args.model)
    preds = filter_ungraded_predictions(preds, ctx["grades"])
    if preds.empty:
        print("Nothing new to grade.")
        return 0

    graded = grade_predictions(preds, schedule)
    if graded.empty:
        print("No overlapping completed games for these predictions.")
        return 0

    append_parquet(GRADES_PATH, graded)
    refresh_prediction_views()
    metrics = summarize_prediction_accuracy(graded)
    print(f"Graded {len(graded):,} rows -> {GRADES_PATH}")
    for key, value in metrics.items():
        if "accuracy" in key:
            print(f"  {key}: {value:.1%}")
        else:
            print(f"  {key}: {value:.3f}" if isinstance(value, float) else f"  {key}: {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
