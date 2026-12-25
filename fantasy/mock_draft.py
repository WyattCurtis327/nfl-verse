"""12-team snake mock using REAL MFL (Yahoo 864832) scoring and roster needs."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import pandas as pd

from common import FANTASY_ARTIFACTS_DIR, FANTASY_SETTINGS_DIR
from weekly.setup_duckdb import setup

SKILL_SRC = FANTASY_ARTIFACTS_DIR / "fantasy_2026_top100_league.csv"
OUT = FANTASY_SETTINGS_DIR / "REAL_MFL_2026_mock_draft.csv"

N_TEAMS = 12
ROSTER_SIZE = 16
STARTER_NEED = {"QB": 1, "RB": 2, "WR": 3, "TE": 1, "K": 1, "DEF": 1}
FLEX_POSITIONS = ("RB", "WR", "TE")
REPLACEMENT_N = {"QB": 12, "RB": 24, "WR": 36, "TE": 12, "K": 12, "DEF": 12}
STARTER_BONUS = 100.0
FLEX_BONUS = 40.0

# League DST points-allowed buckets (Yahoo 864832)
PA_BUCKETS = (
    (0, 0, 10.0),
    (1, 6, 7.0),
    (7, 13, 4.0),
    (14, 20, 1.0),
    (21, 27, 0.0),
    (28, 34, -1.0),
    (35, 200, -4.0),
)


def _pa_points(pts_allowed: float) -> float:
    allowed = int(pts_allowed)
    for lo, hi, value in PA_BUCKETS:
        if lo <= allowed <= hi:
            return value
    return -4.0


def _replacement(frame: pd.DataFrame) -> dict[str, float]:
    out: dict[str, float] = {}
    for pos, n in REPLACEMENT_N.items():
        sub = frame.loc[frame["position"] == pos, "league_pts"]
        if sub.empty:
            out[pos] = 0.0
            continue
        top = sub.nlargest(min(n, len(sub)))
        out[pos] = float(top.min())
    return out


def _load_kickers(con) -> pd.DataFrame:
    kicks = con.sql(
        """
        SELECT
            p.kicker_player_id AS player_id,
            ANY_VALUE(p.kicker_player_name) AS pbp_name,
            COUNT(DISTINCT p.game_id) AS games,
            SUM(CASE
                WHEN p.field_goal_result = 'made' AND p.kick_distance BETWEEN 0 AND 19
                THEN 1 ELSE 0 END) AS fg_0_19,
            SUM(CASE
                WHEN p.field_goal_result = 'made' AND p.kick_distance BETWEEN 20 AND 29
                THEN 1 ELSE 0 END) AS fg_20_29,
            SUM(CASE
                WHEN p.field_goal_result = 'made' AND p.kick_distance BETWEEN 30 AND 39
                THEN 1 ELSE 0 END) AS fg_30_39,
            SUM(CASE
                WHEN p.field_goal_result = 'made' AND p.kick_distance BETWEEN 40 AND 49
                THEN 1 ELSE 0 END) AS fg_40_49,
            SUM(CASE
                WHEN p.field_goal_result = 'made' AND p.kick_distance >= 50
                THEN 1 ELSE 0 END) AS fg_50,
            SUM(CASE WHEN p.extra_point_result = 'good' THEN 1 ELSE 0 END) AS pat
        FROM fact_play p
        INNER JOIN dim_game s USING (game_id)
        WHERE p.season = 2025
          AND s.game_type = 'REG'
          AND p.kicker_player_id IS NOT NULL
        GROUP BY 1
        """
    ).df()
    roster = con.sql(
        """
        SELECT
            gsis_id AS player_id,
            full_name,
            team,
            position,
            status,
            years_exp
        FROM dim_player_season
        WHERE season = 2026 AND position = 'K'
        QUALIFY ROW_NUMBER() OVER (
            PARTITION BY gsis_id
            ORDER BY CASE WHEN status = 'ACT' THEN 0 ELSE 1 END, team
        ) = 1
        """
    ).df()
    frame = roster.merge(kicks, on="player_id", how="left")
    for col in ("games", "fg_0_19", "fg_20_29", "fg_30_39", "fg_40_49", "fg_50", "pat"):
        frame[col] = frame[col].fillna(0)
    frame["league_pts"] = (
        3 * frame["fg_0_19"]
        + 3 * frame["fg_20_29"]
        + 3 * frame["fg_30_39"]
        + 4 * frame["fg_40_49"]
        + 5 * frame["fg_50"]
        + 1 * frame["pat"]
    )
    frame["name"] = frame["full_name"].fillna(frame["pbp_name"])
    frame["category"] = "K"
    return frame


def _load_dst(con) -> pd.DataFrame:
    games = con.sql(
        """
        SELECT game_id, home_team, away_team, home_score, away_score
        FROM dim_game
        WHERE season = 2025 AND game_type = 'REG'
          AND home_score IS NOT NULL AND away_score IS NOT NULL
        """
    ).df()
    rows = []
    for rec in games.itertuples(index=False):
        rows.append({"team": rec.home_team, "game_id": rec.game_id, "pa": rec.away_score})
        rows.append({"team": rec.away_team, "game_id": rec.game_id, "pa": rec.home_score})
    allowed = pd.DataFrame(rows)
    allowed["pa_pts"] = allowed["pa"].map(_pa_points)
    pa = allowed.groupby("team", as_index=False).agg(games=("game_id", "nunique"), pa_pts=("pa_pts", "sum"))

    events = con.sql(
        """
        SELECT
            p.defteam AS team,
            COUNT(DISTINCT p.game_id) AS event_games,
            SUM(COALESCE(p.sack, 0)) AS sacks,
            SUM(COALESCE(p.interception, 0)) AS ints,
            SUM(CASE WHEN p.fumble_lost = 1 THEN 1 ELSE 0 END) AS fumble_rec,
            SUM(COALESCE(p.safety, 0)) AS safeties,
            SUM(CASE
                WHEN p.field_goal_result = 'blocked' OR COALESCE(p.punt_blocked, 0) = 1
                THEN 1 ELSE 0 END) AS blocks,
            SUM(COALESCE(p.return_touchdown, 0)) AS return_td,
            SUM(COALESCE(p.defensive_extra_point_conv, 0)) AS xp_ret
        FROM fact_play p
        INNER JOIN dim_game s USING (game_id)
        WHERE p.season = 2025 AND s.game_type = 'REG' AND p.defteam IS NOT NULL
        GROUP BY 1
        """
    ).df()
    frame = pa.merge(events, on="team", how="left")
    for col in ("sacks", "ints", "fumble_rec", "safeties", "blocks", "return_td", "xp_ret"):
        frame[col] = frame[col].fillna(0)
    frame["league_pts"] = (
        frame["pa_pts"]
        + 1 * frame["sacks"]
        + 2 * frame["ints"]
        + 2 * frame["fumble_rec"]
        + 6 * frame["return_td"]
        + 2 * frame["safeties"]
        + 2 * frame["blocks"]
        + 2 * frame["xp_ret"]
    )
    frame["player_id"] = frame["team"].map(lambda t: f"DST-{t}")
    frame["name"] = frame["team"].map(lambda t: f"{t} DST")
    frame["full_name"] = frame["name"]
    frame["position"] = "DEF"
    frame["category"] = "DEF"
    frame["status"] = "ACT"
    frame["years_exp"] = 0
    return frame


def _load_players() -> pd.DataFrame:
    skill = pd.read_csv(SKILL_SRC)
    skill["position"] = skill["category"]
    skill["name"] = skill["name"].fillna(skill["full_name"])
    con = setup()
    kickers = _load_kickers(con)
    dst = _load_dst(con)
    con.close()

    keep = [
        "player_id",
        "name",
        "team",
        "position",
        "category",
        "status",
        "years_exp",
        "games",
        "league_pts",
        "rank",
    ]
    kickers["rank"] = 0
    dst["rank"] = 0
    for frame in (skill, kickers, dst):
        for col in keep:
            if col not in frame.columns:
                frame[col] = None
    pool = pd.concat(
        [skill[keep], kickers[keep], dst[keep]],
        ignore_index=True,
    )
    pool = pool[pool["name"].notna() & (pool["name"].astype(str).str.strip() != "")].copy()
    pool["league_pts"] = pool["league_pts"].fillna(0.0)
    pool["games"] = pool["games"].fillna(0)
    pool["years_exp"] = pool["years_exp"].fillna(0)
    pool["league_ppg"] = pool["league_pts"] / pool["games"].clip(lower=1)
    pool["pos_rank"] = (
        pool.groupby("position")["league_pts"].rank(method="first", ascending=False).astype(int)
    )
    repl = _replacement(pool)
    pool["replacement_pts"] = pool["position"].map(repl)
    pool["vorp"] = pool["league_pts"] - pool["replacement_pts"]
    return pool.reset_index(drop=True)


@dataclass
class TeamState:
    slot: int
    name: str
    roster: list[int] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=lambda: {p: 0 for p in STARTER_NEED})

    def holes(self) -> int:
        holes = 0
        for pos, need in STARTER_NEED.items():
            holes += max(0, need - self.counts[pos])
        extras = sum(max(0, self.counts[p] - STARTER_NEED[p]) for p in FLEX_POSITIONS)
        if extras < 1:
            holes += 1
        return holes

    def classify(self, pos: str) -> str:
        if pos in STARTER_NEED and self.counts[pos] < STARTER_NEED[pos]:
            return "STARTER"
        if pos in FLEX_POSITIONS:
            extras = sum(max(0, self.counts[p] - STARTER_NEED[p]) for p in FLEX_POSITIONS)
            if extras < 1:
                return "FLEX"
        return "BENCH"

    def pick_score(self, row: pd.Series) -> tuple[float, str]:
        pos = str(row["position"])
        role = self.classify(pos)
        score = float(row["vorp"])
        remaining = ROSTER_SIZE - len(self.roster)
        holes = self.holes()

        if pos in ("K", "DEF"):
            # Streamable slots: only take K/DEF when a later pick cannot fill the hole.
            if self.counts[pos] >= 1:
                return -10_000.0, "BENCH"
            if remaining > holes:
                return -10_000.0, "STARTER"
            score += STARTER_BONUS
            role = "STARTER"
        elif role == "STARTER":
            score += STARTER_BONUS
        elif role == "FLEX":
            score += FLEX_BONUS

        if pos == "QB" and self.counts["QB"] >= 2:
            score -= 80.0
        if pos == "TE" and self.counts["TE"] >= 2:
            score -= 30.0
        if pos == "QB" and self.counts["QB"] >= 1 and remaining > holes + 2:
            # Prefer filling remaining skill holes before a backup QB
            score -= 15.0
        return score, role

    def add(self, idx: int, pos: str) -> None:
        self.roster.append(idx)
        self.counts[pos] = self.counts.get(pos, 0) + 1


def _snake_owner(overall: int) -> int:
    rnd = (overall - 1) // N_TEAMS
    spot = (overall - 1) % N_TEAMS
    return spot + 1 if rnd % 2 == 0 else N_TEAMS - spot


def run_mock(pool: pd.DataFrame) -> pd.DataFrame:
    teams = [TeamState(slot=i, name=f"Team {i}") for i in range(1, N_TEAMS + 1)]
    available = set(pool.index)
    picks: list[dict] = []
    total_picks = N_TEAMS * ROSTER_SIZE

    for overall in range(1, total_picks + 1):
        rnd = (overall - 1) // N_TEAMS + 1
        pick_in_round = (overall - 1) % N_TEAMS + 1
        slot = _snake_owner(overall)
        team = teams[slot - 1]

        scored: list[tuple[float, float, int, str]] = []
        for idx in available:
            row = pool.loc[idx]
            score, role = team.pick_score(row)
            scored.append((score, float(row["vorp"]), idx, role))
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        best_score, _best_vorp, best_idx, best_role = scored[0]
        runner = scored[1] if len(scored) > 1 else None

        row = pool.loc[best_idx]
        pos = str(row["position"])
        team.add(best_idx, pos)
        available.remove(best_idx)

        reason = (
            f"{best_role} hole"
            if best_role in ("STARTER", "FLEX")
            else "best remaining VORP for bench"
        )
        if pos in ("K", "DEF") and best_role == "STARTER":
            reason = f"fill required {pos} before roster closes"

        picks.append(
            {
                "overall_pick": overall,
                "round": rnd,
                "pick_in_round": pick_in_round,
                "draft_slot": slot,
                "team": team.name,
                "player": row["name"],
                "nfl_team": row["team"],
                "position": pos,
                "pos_rank": int(row["pos_rank"]),
                "need": best_role,
                "league_pts": round(float(row["league_pts"]), 2),
                "league_ppg": round(float(row["league_ppg"]), 2),
                "vorp": round(float(row["vorp"]), 2),
                "pick_score": round(float(best_score), 2),
                "games": int(row["games"]),
                "years_exp": int(row["years_exp"]) if pd.notna(row["years_exp"]) else "",
                "status": row["status"] if pd.notna(row["status"]) else "",
                "player_id": row["player_id"],
                "runner_up": pool.loc[runner[2], "name"] if runner else "",
                "runner_up_pos": pool.loc[runner[2], "position"] if runner else "",
                "runner_up_score": round(float(runner[0]), 2) if runner else "",
                "reason": reason,
            }
        )

    return pd.DataFrame(picks)


def main() -> None:
    if not SKILL_SRC.exists():
        raise SystemExit(f"Missing {SKILL_SRC}. Run python -m fantasy.ranks first.")
    pool = _load_players()
    board = run_mock(pool)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    board.to_csv(OUT, index=False)
    print(f"Wrote {OUT} ({len(board)} picks)")
    print("\nRound 1")
    print(
        board.loc[board["round"] == 1, ["overall_pick", "team", "player", "position", "vorp", "need"]]
        .to_string(index=False)
    )
    print("\nTeam 1 roster")
    print(
        board.loc[
            board["draft_slot"] == 1,
            ["overall_pick", "round", "player", "position", "need", "league_pts", "vorp"],
        ].to_string(index=False)
    )


if __name__ == "__main__":
    main()
