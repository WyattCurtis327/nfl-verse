from __future__ import annotations

from typing import Any

import duckdb
import pandas as pd

from analytics.db import missing_reason
from analytics.queries import latest_prediction_snapshot, net_unit
from predictions.simulation import DEFAULT_PICK_THRESHOLD


def build_plays(
    con: duckdb.DuckDBPyConnection,
    season: int,
    week: int,
    threshold: float = DEFAULT_PICK_THRESHOLD,
) -> dict[str, Any]:
    snapshot = latest_prediction_snapshot(con, season, week)
    frame = snapshot.frame
    if frame.empty:
        return {"plays": [], "reason": snapshot.reason or "no_predictions"}
    ens = frame[frame["model_id"] == "ensemble"]
    if ens.empty:
        return {"plays": [], "reason": "no_ensemble_picks"}
    base = frame[frame["model_id"] != "ensemble"]
    plays: list[dict[str, Any]] = []
    for row in ens.itertuples(index=False):
        game_base = base[base["away_abbr"].eq(row.away_abbr) & base["home_abbr"].eq(row.home_abbr)]
        n_base = int(game_base.shape[0])
        game = f"{row.away_abbr}@{row.home_abbr}"
        spread_conf = getattr(row, "spread_confidence", None)
        if not pd.isna(spread_conf) and float(spread_conf) >= threshold:
            agree = int(game_base["spread_pick"].eq(row.spread_pick).sum()) if n_base else 0
            line = getattr(row, "home_spread", None)
            if pd.isna(line):
                line = None
            plays.append(
                {
                    "game": game,
                    "market": "spread",
                    "pick": row.spread_pick,
                    "line": line,
                    "confidence": float(spread_conf),
                    "models_agree": agree,
                    "n_base_models": n_base,
                }
            )
        total_conf = getattr(row, "total_confidence", None)
        if not pd.isna(total_conf) and float(total_conf) >= threshold:
            agree = int(game_base["total_pick"].eq(row.total_pick).sum()) if n_base else 0
            line = getattr(row, "total_line", None)
            if pd.isna(line):
                line = None
            plays.append(
                {
                    "game": game,
                    "market": "total",
                    "pick": row.total_pick,
                    "line": line,
                    "confidence": float(total_conf),
                    "models_agree": agree,
                    "n_base_models": n_base,
                }
            )
    return {"plays": plays, "reason": None}


def rank_units(frame: pd.DataFrame) -> pd.DataFrame:
    ranked = frame.copy()
    n = len(ranked)
    ranked["off_rank"] = ranked["off_epa_per_play"].rank(ascending=False, method="min")
    ranked["def_rank"] = ranked["def_epa_per_play"].rank(ascending=True, method="min")
    ranked["net_rank"] = ranked["net_epa"].rank(ascending=False, method="min")
    ranked["ppg_rank"] = ranked["ppg"].rank(ascending=False, method="min")
    ranked["papg_rank"] = ranked["papg"].rank(ascending=True, method="min")
    ranked["_n"] = n
    return ranked


def _bottom5(rank: float, n: int) -> bool:
    return rank >= n - 4


def _top5(rank: float) -> bool:
    return rank <= 5


def flags_for_slate(ranked: pd.DataFrame, games: pd.DataFrame) -> list[dict[str, Any]]:
    by_team = ranked.set_index("team")
    flags: list[dict[str, Any]] = []
    for game in games.itertuples(index=False):
        for team, opp in ((game.away_team, game.home_team), (game.home_team, game.away_team)):
            if team not in by_team.index or opp not in by_team.index:
                continue
            t = by_team.loc[team]
            o = by_team.loc[opp]
            n = int(t["_n"])
            candidates: list[dict[str, Any]] = []
            if _top5(t["off_rank"]) and _bottom5(o["def_rank"], n):
                candidates.append(
                    {
                        "team": team,
                        "opponent": opp,
                        "kind": "offense_vs_weak_defense",
                        "priority": 1,
                        "text": (
                            f"{team} offense (off EPA #{int(t['off_rank'])}) vs "
                            f"{opp} defense (EPA allowed #{int(o['def_rank'])})"
                        ),
                    }
                )
            if _top5(t["def_rank"]) and _top5(o["off_rank"]):
                candidates.append(
                    {
                        "team": team,
                        "opponent": opp,
                        "kind": "defense_vs_strong_offense",
                        "priority": 2,
                        "text": (
                            f"{team} defense (EPA allowed #{int(t['def_rank'])}) vs "
                            f"{opp} offense (off EPA #{int(o['off_rank'])})"
                        ),
                    }
                )
            if abs(t["net_rank"] - o["net_rank"]) >= 20:
                candidates.append(
                    {
                        "team": team,
                        "opponent": opp,
                        "kind": "net_gap",
                        "priority": 3,
                        "text": (
                            f"{team} net EPA #{int(t['net_rank'])} vs "
                            f"{opp} net EPA #{int(o['net_rank'])}"
                        ),
                    }
                )
            if _top5(t["ppg_rank"]) and _bottom5(o["papg_rank"], n):
                candidates.append(
                    {
                        "team": team,
                        "opponent": opp,
                        "kind": "scoring",
                        "priority": 4,
                        "text": (
                            f"{team} scoring (PPG #{int(t['ppg_rank'])}) vs "
                            f"{opp} (PAPG #{int(o['papg_rank'])})"
                        ),
                    }
                )
            candidates.sort(key=lambda r: r["priority"])
            flags.extend(candidates[:2])
    return flags


def build_flags(
    con: duckdb.DuckDBPyConnection,
    *,
    board_season: int,
    board_week: int,
    stats_season: int,
) -> dict[str, Any]:
    net = net_unit(con, stats_season)
    if net.reason:
        return {"flags": [], "reason": net.reason}
    reason = missing_reason(con, "schedules")
    if reason:
        return {"flags": [], "reason": reason}
    games = con.execute(
        """
        SELECT away_team, home_team
        FROM schedules
        WHERE season = ? AND week = ?
          AND game_type IN ('REG', 'WC', 'DIV', 'CON', 'SB')
        """,
        [board_season, board_week],
    ).df()
    ranked = rank_units(net.frame)
    return {"flags": flags_for_slate(ranked, games), "reason": None}


def build_recommendations(
    con: duckdb.DuckDBPyConnection,
    *,
    season: int,
    week: int,
    stats_season: int,
    threshold: float = DEFAULT_PICK_THRESHOLD,
) -> dict[str, Any]:
    plays = build_plays(con, season, week, threshold=threshold)
    flags = build_flags(
        con,
        board_season=season,
        board_week=week,
        stats_season=stats_season,
    )
    return {
        "plays": plays["plays"],
        "flags": flags["flags"],
        "reason": plays["reason"],
        "flags_reason": flags["reason"],
    }
