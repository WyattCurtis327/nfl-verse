"""Walk-forward season replay: prior-history cutoff, shrinkage, and reporting."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from predictions.models.common import MODEL_IDS
from predictions.models.ensemble import DEFAULT_ENSEMBLE_WEIGHTS
from predictions.simulation import (
    DEFAULT_MARKET_BLEND,
    DEFAULT_NFELO_BLEND,
    DEFAULT_PICK_THRESHOLD,
    GAME_TYPES_REG_PLAYOFF,
    filter_schedule_game_types,
)
from predictions.store import PREDICTIONS_DIR


def walkforward_predictions_path(season: int) -> Path:
    return PREDICTIONS_DIR / f"walkforward_{season}.parquet"


def walkforward_grades_path(season: int) -> Path:
    return PREDICTIONS_DIR / f"walkforward_{season}_grades.parquet"


DEFAULT_PRIOR_STRENGTH = 64

BASE_MODEL_IDS: tuple[str, ...] = tuple(mid for mid in MODEL_IDS if mid != "ensemble")

THRESHOLD_CANDIDATES: tuple[float, ...] = (0.50, 0.52, 0.54, 0.55, 0.56, 0.58, 0.60)
MIN_THRESHOLD_PLAYS = 8

MARKET_BLEND_CANDIDATES: tuple[float, ...] = (0.20, 0.35, 0.50)
NFELO_BLEND_CANDIDATES: tuple[float, ...] = (0.15, 0.30, 0.45)
BLEND_SEARCH_SIMULATIONS = 2000


def select_empirical_blends(
    scored: dict[tuple[float, float], float],
    *,
    default_market: float = DEFAULT_MARKET_BLEND,
    default_nfelo: float = DEFAULT_NFELO_BLEND,
) -> tuple[float, float]:
    if not scored:
        return default_market, default_nfelo
    best_pair = (default_market, default_nfelo)
    best_ats = -1.0
    best_dist = 0.0
    for pair, ats in scored.items():
        dist = (pair[0] - default_market) ** 2 + (pair[1] - default_nfelo) ** 2
        if ats > best_ats or (ats == best_ats and dist < best_dist):
            best_ats = ats
            best_pair = pair
            best_dist = dist
    return best_pair


def _cover_max(frame: pd.DataFrame) -> pd.Series:
    away = frame["away_cover_pct"].astype(float)
    home = frame["home_cover_pct"].astype(float)
    return away.combine(home, max)


def count_plays(picks: pd.DataFrame, *, threshold: float) -> int:
    if picks.empty or "away_cover_pct" not in picks.columns:
        return 0
    return int((_cover_max(picks) >= threshold).sum())


def replay_threshold(
    picks: pd.DataFrame,
    grades: pd.DataFrame,
    *,
    default_threshold: float = DEFAULT_PICK_THRESHOLD,
) -> float:
    """Return the candidate with the best play-ATS. Ties keep the value closer to default."""
    picks = _adapted_grades(picks)
    grades = _adapted_grades(grades)
    if picks.empty or grades.empty or "prediction_id" not in picks.columns:
        return default_threshold
    ensemble = picks[picks["model_id"] == "ensemble"].copy() if "model_id" in picks.columns else picks
    merged = ensemble.merge(
        grades[["prediction_id", "spread_correct", "spread_push"]],
        on="prediction_id",
        how="inner",
    )
    merged = _non_push_spread(merged)
    if merged.empty:
        return default_threshold

    best_t = default_threshold
    best_ats = -1.0
    best_dist = abs(default_threshold - default_threshold)
    for candidate in THRESHOLD_CANDIDATES:
        plays = merged[_cover_max(merged) >= candidate]
        if len(plays) < MIN_THRESHOLD_PLAYS:
            continue
        ats = float(plays["spread_correct"].mean())
        dist = abs(candidate - default_threshold)
        if ats > best_ats or (ats == best_ats and dist < best_dist):
            best_ats = ats
            best_t = candidate
            best_dist = dist
    return best_t


@dataclass(frozen=True)
class WalkforwardSettings:
    weights: dict[str, float]
    pick_threshold: float
    market_blend: float
    nfelo_blend: float

    @classmethod
    def frozen_defaults(cls) -> WalkforwardSettings:
        return cls(
            weights=dict(DEFAULT_ENSEMBLE_WEIGHTS),
            pick_threshold=DEFAULT_PICK_THRESHOLD,
            market_blend=DEFAULT_MARKET_BLEND,
            nfelo_blend=DEFAULT_NFELO_BLEND,
        )


def shrinkage_lambda(n_grades: int, prior_strength: int = DEFAULT_PRIOR_STRENGTH) -> float:
    if n_grades <= 0:
        return 0.0
    return n_grades / (n_grades + prior_strength)


def nfelo_available_for_week(ratings: pd.DataFrame, *, season: int, week: int) -> bool:
    if ratings.empty or not {"season", "week"}.issubset(ratings.columns):
        return False
    return bool(
        ratings["season"].eq(season).any()
        and ratings.loc[ratings["season"].eq(season), "week"].eq(week).any()
    )


def cut_prior_history(
    frame: pd.DataFrame,
    *,
    season: int,
    week: int,
) -> pd.DataFrame:
    """Keep rows strictly before season/week. Drop preseason when labeled."""
    if frame.empty or "season" not in frame.columns or "week" not in frame.columns:
        return frame.iloc[0:0].copy() if not frame.empty else frame.copy()

    out = frame.copy()
    if "game_type" in out.columns:
        out = out[out["game_type"] != "PRE"]
    prior = (out["season"] < season) | ((out["season"] == season) & (out["week"] < week))
    return out.loc[prior].copy()


def list_walkforward_weeks(
    odds: pd.DataFrame,
    schedule: pd.DataFrame,
    *,
    season: int,
    start_week: int = 1,
    end_week: int = 22,
) -> list[int]:
    """Sorted REG + postseason weeks that have both schedule games and odds."""
    if odds.empty or schedule.empty or "week" not in odds.columns:
        return []

    sched = filter_schedule_game_types(schedule, game_types=GAME_TYPES_REG_PLAYOFF)
    if "season" in sched.columns:
        sched = sched[sched["season"] == season]
    sched_weeks = set(sched["week"].dropna().astype(int))

    odds_season = odds.copy()
    if "season" in odds_season.columns:
        odds_season = odds_season[odds_season["season"] == season]
    odds_weeks = set(odds_season["week"].dropna().astype(int))

    weeks = sorted(sched_weeks & odds_weeks)
    return [week for week in weeks if start_week <= week <= end_week]


def _adapted_grades(grades: pd.DataFrame) -> pd.DataFrame:
    if grades.empty or "track" not in grades.columns:
        return grades
    return grades[grades["track"] == "adapted"].copy()


def _non_push_spread(grades: pd.DataFrame) -> pd.DataFrame:
    if grades.empty or "spread_correct" not in grades.columns:
        return grades.iloc[0:0].copy() if not grades.empty else grades.copy()
    push = grades["spread_push"] == True  # noqa: E712
    return grades.loc[~push & grades["spread_correct"].notna()].copy()


def ensemble_grade_count(grades: pd.DataFrame) -> int:
    subset = _non_push_spread(_adapted_grades(grades))
    if subset.empty or "model_id" not in subset.columns:
        return 0
    return int(subset["model_id"].eq("ensemble").sum())


def empirical_weights_from_grades(grades: pd.DataFrame) -> dict[str, float]:
    subset = _non_push_spread(_adapted_grades(grades))
    raw: dict[str, float] = {}
    for mid in BASE_MODEL_IDS:
        model_rows = subset[subset["model_id"] == mid] if not subset.empty else subset
        if model_rows.empty:
            ats = 0.01
        else:
            ats = max(float(model_rows["spread_correct"].mean()), 0.01)
        raw[mid] = ats
    total = sum(raw.values())
    return {mid: value / total for mid, value in raw.items()}


def shrink_weights(
    default_weights: dict[str, float],
    empirical_weights: dict[str, float],
    lam: float,
) -> dict[str, float]:
    blended = {
        mid: (1.0 - lam) * default_weights[mid] + lam * empirical_weights[mid]
        for mid in BASE_MODEL_IDS
    }
    total = sum(blended.values())
    return {mid: value / total for mid, value in blended.items()}


def update_adapted_settings(
    current: WalkforwardSettings,
    *,
    picks: pd.DataFrame,
    grades: pd.DataFrame,
    defaults: WalkforwardSettings | None = None,
    prior_strength: int = DEFAULT_PRIOR_STRENGTH,
    empirical_blends: tuple[float, float] | None = None,
) -> WalkforwardSettings:
    base = defaults or WalkforwardSettings.frozen_defaults()
    grades = _adapted_grades(grades)
    n_grades = ensemble_grade_count(grades)
    if n_grades <= 0:
        return current
    lam = shrinkage_lambda(n_grades, prior_strength=prior_strength)
    weights = shrink_weights(base.weights, empirical_weights_from_grades(grades), lam)
    empirical_t = replay_threshold(picks, grades, default_threshold=base.pick_threshold)
    threshold = (1.0 - lam) * base.pick_threshold + lam * empirical_t
    market = current.market_blend
    nfelo = current.nfelo_blend
    if empirical_blends is not None:
        market = (1.0 - lam) * base.market_blend + lam * empirical_blends[0]
        nfelo = (1.0 - lam) * base.nfelo_blend + lam * empirical_blends[1]
    return WalkforwardSettings(
        weights=weights,
        pick_threshold=threshold,
        market_blend=market,
        nfelo_blend=nfelo,
    )


def all_game_ats(grades: pd.DataFrame) -> tuple[float | None, int, int]:
    subset = _non_push_spread(grades)
    n = len(subset)
    if n == 0:
        return None, 0, 0
    hits = int(subset["spread_correct"].sum())
    return hits / n, hits, n


def stamp_track(
    picks: pd.DataFrame,
    *,
    track: str,
    settings: WalkforwardSettings,
) -> pd.DataFrame:
    out = picks.copy()
    out["track"] = track
    out["pick_threshold"] = settings.pick_threshold
    out["market_blend"] = settings.market_blend
    out["nfelo_blend"] = settings.nfelo_blend
    for mid, weight in settings.weights.items():
        out[f"weight_{mid}"] = weight
    return out


def attach_track(grades: pd.DataFrame, picks: pd.DataFrame) -> pd.DataFrame:
    """Ensure grade rows have track, joining from picks on prediction_id if needed."""
    if grades.empty:
        return grades
    if "track" in grades.columns and grades["track"].notna().any():
        return grades
    if picks.empty or "prediction_id" not in picks.columns or "track" not in picks.columns:
        return grades
    meta = picks[["prediction_id", "track"]].drop_duplicates("prediction_id")
    return grades.merge(meta, on="prediction_id", how="left")


def play_ats(
    picks: pd.DataFrame,
    grades: pd.DataFrame,
    *,
    threshold: float,
) -> tuple[float | None, int, int]:
    if picks.empty or grades.empty or "prediction_id" not in picks.columns:
        return None, 0, 0
    ensemble = picks[picks["model_id"] == "ensemble"] if "model_id" in picks.columns else picks
    merged = ensemble.merge(
        grades[["prediction_id", "spread_correct", "spread_push"]],
        on="prediction_id",
        how="inner",
    )
    merged = _non_push_spread(merged)
    if merged.empty:
        return None, 0, 0
    plays = merged[_cover_max(merged) >= threshold]
    n = len(plays)
    if n == 0:
        return None, 0, 0
    hits = int(plays["spread_correct"].sum())
    return hits / n, hits, n


def _ats_ou_line(grades: pd.DataFrame) -> str:
    ats, hits, n = all_game_ats(grades)
    if ats is None:
        ats_txt = "ATS n/a"
    else:
        ats_txt = f"ATS {ats:.1%} ({hits}/{n})"
    if "total_correct" not in grades.columns:
        return f"{ats_txt}  O/U n/a"
    total_push = grades["total_push"] == True  # noqa: E712
    totals = grades.loc[~total_push & grades["total_correct"].notna()]
    if totals.empty:
        return f"{ats_txt}  O/U n/a"
    ou_txt = f"O/U {totals['total_correct'].mean():.1%} ({int(totals['total_correct'].sum())}/{len(totals)})"
    return f"{ats_txt}  {ou_txt}"


def format_walkforward_report(
    grades: pd.DataFrame,
    *,
    week_log: list[dict],
    final_settings: WalkforwardSettings,
) -> str:
    frozen = grades[grades["track"] == "frozen"] if "track" in grades.columns else grades.iloc[0:0]
    adapted = grades[grades["track"] == "adapted"] if "track" in grades.columns else grades.iloc[0:0]
    frozen_ens = frozen[frozen["model_id"] == "ensemble"] if "model_id" in frozen.columns else frozen
    adapted_ens = adapted[adapted["model_id"] == "ensemble"] if "model_id" in adapted.columns else adapted
    f_ats, f_hits, f_n = all_game_ats(frozen_ens)
    a_ats, a_hits, a_n = all_game_ats(adapted_ens)
    if f_ats is None or a_ats is None:
        winner = "not enough graded ensemble games to compare"
    elif a_ats > f_ats:
        winner = "adapted beat frozen on all-game ATS"
    elif a_ats < f_ats:
        winner = "frozen beat adapted on all-game ATS"
    else:
        winner = "adapted tied frozen on all-game ATS"

    lines = [
        "Walk-forward season report",
        f"  frozen ensemble  {_ats_ou_line(frozen_ens)}",
        f"  adapted ensemble {_ats_ou_line(adapted_ens)}",
        f"  {winner}",
        "",
        "Per-model (adapted track, ATS first; O/U is a report card):",
    ]
    for mid in (*BASE_MODEL_IDS, "ensemble"):
        model_grades = adapted[adapted["model_id"] == mid] if "model_id" in adapted.columns else adapted.iloc[0:0]
        frozen_model = frozen[frozen["model_id"] == mid] if "model_id" in frozen.columns else frozen.iloc[0:0]
        lines.append(f"  {mid:20} adapted {_ats_ou_line(model_grades)} | frozen {_ats_ou_line(frozen_model)}")

    lines.append("")
    lines.append("Week-by-week:")
    for row in week_log:
        weights = ",".join(f"{k}={v:.3f}" for k, v in row["weights"].items())
        play = row.get("play_ats")
        play_txt = "n/a" if play is None else f"{play:.1%}"
        lines.append(
            f"  week {row['week']}: frozen_ats={row['frozen_ats']} adapted_ats={row['adapted_ats']} "
            f"lambda={row['lambda']:.3f} plays={row['plays']} play_ats={play_txt} "
            f"thr={row['pick_threshold']:.3f} mkt={row['market_blend']:.3f} nfelo={row['nfelo_blend']:.3f} "
            f"weights={weights}"
        )

    lines.append("")
    lines.append("Final adapted knobs:")
    lines.append(f"  pick_threshold={final_settings.pick_threshold:.4f}")
    lines.append(f"  market_blend={final_settings.market_blend:.4f}")
    lines.append(f"  nfelo_blend={final_settings.nfelo_blend:.4f}")
    lines.append("Final adapted weights:")
    for mid, weight in final_settings.weights.items():
        lines.append(f"  {mid}={weight:.4f}")
    return "\n".join(lines)
