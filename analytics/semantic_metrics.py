"""Superset dataset metrics that match the dbt MetricFlow definitions.

Ratio metrics are SUM/SUM so a season query does not average per-game rates.
Dataset metric names match MetricFlow metric names on the same grain.
"""

from __future__ import annotations

from typing import TypedDict


class DatasetMetric(TypedDict, total=False):
    metric_name: str
    expression: str
    verbose_name: str
    description: str
    d3format: str


def _metric(
    name: str,
    expression: str,
    verbose_name: str | None = None,
    *,
    description: str | None = None,
    d3format: str | None = None,
) -> DatasetMetric:
    payload: DatasetMetric = {
        "metric_name": name,
        "expression": expression,
        "verbose_name": verbose_name or name,
    }
    if description:
        payload["description"] = description
    if d3format:
        payload["d3format"] = d3format
    return payload


TEAM_GAME_METRICS: tuple[DatasetMetric, ...] = (
    _metric("off_games", "COUNT(*)", "Offensive games"),
    _metric("off_plays", "SUM(plays)", "Offensive plays"),
    _metric("off_epa", "SUM(epa)", "Offensive EPA"),
    _metric("off_epa_plays", "SUM(off_epa_plays)", "Offensive EPA plays"),
    _metric(
        "off_epa_per_play",
        "SUM(epa) / NULLIF(SUM(off_epa_plays), 0)",
        "Offensive EPA per play",
        description="Higher is better. Play-weighted, not an average of game rates.",
        d3format="+.3f",
    ),
    _metric("pass_epa", "SUM(pass_epa)", "Pass EPA"),
    _metric("pass_epa_plays", "SUM(pass_epa_plays)", "Pass EPA plays"),
    _metric(
        "pass_epa_per_play",
        "SUM(pass_epa) / NULLIF(SUM(pass_epa_plays), 0)",
        "Pass EPA per play",
        d3format="+.3f",
    ),
    _metric("rush_epa", "SUM(rush_epa)", "Rush EPA"),
    _metric("rush_epa_plays", "SUM(rush_epa_plays)", "Rush EPA plays"),
    _metric(
        "rush_epa_per_play",
        "SUM(rush_epa) / NULLIF(SUM(rush_epa_plays), 0)",
        "Rush EPA per play",
        d3format="+.3f",
    ),
    _metric("successes", "SUM(successes)", "Successes"),
    _metric("success_plays", "SUM(success_plays)", "Success plays"),
    _metric(
        "success_rate",
        "SUM(successes) / NULLIF(SUM(success_plays), 0)",
        "Success rate",
        d3format=".1%",
    ),
    _metric("yards", "SUM(yards)", "Yards"),
    _metric(
        "yards_per_play",
        "SUM(yards) / NULLIF(SUM(plays), 0)",
        "Yards per play",
        d3format=".2f",
    ),
    _metric("passing_yards", "SUM(passing_yards)", "Passing yards"),
    _metric("rushing_yards", "SUM(rushing_yards)", "Rushing yards"),
    _metric("touchdowns", "SUM(touchdowns)", "Touchdowns"),
    _metric("interceptions_thrown", "SUM(interceptions)", "Interceptions thrown"),
    _metric("sacks_taken", "SUM(sacks_taken)", "Sacks taken"),
    _metric("def_plays", "SUM(def_plays)", "Defensive plays"),
    _metric("def_epa_allowed", "SUM(epa_allowed)", "EPA allowed"),
    _metric("def_epa_plays", "SUM(def_epa_plays)", "Defensive EPA plays"),
    _metric(
        "def_epa_per_play",
        "SUM(epa_allowed) / NULLIF(SUM(def_epa_plays), 0)",
        "Defensive EPA per play",
        description="Lower is better. Play-weighted, not an average of game rates.",
        d3format="+.3f",
    ),
    _metric(
        "def_epa_saved",
        "-1.0 * SUM(epa_allowed) / NULLIF(SUM(def_epa_plays), 0)",
        "Defensive EPA saved per play",
        description="Higher is better (-1 * def_epa_per_play). Use on the Y-axis of efficiency quadrants.",
        d3format="+.3f",
    ),
    _metric(
        "pass_epa_allowed",
        "SUM(pass_epa_allowed_sum) / NULLIF(SUM(def_pass_plays), 0)",
        "Pass EPA allowed",
        d3format="+.3f",
    ),
    _metric(
        "rush_epa_allowed",
        "SUM(rush_epa_allowed_sum) / NULLIF(SUM(def_rush_plays), 0)",
        "Rush EPA allowed",
        d3format="+.3f",
    ),
    _metric(
        "success_rate_allowed",
        "SUM(successes_allowed) / NULLIF(SUM(def_success_plays), 0)",
        "Success rate allowed",
        d3format=".1%",
    ),
    _metric(
        "yards_per_play_allowed",
        "SUM(yards_allowed) / NULLIF(SUM(def_plays), 0)",
        "Yards per play allowed",
        d3format=".2f",
    ),
    _metric("sacks", "SUM(sacks)", "Sacks"),
    _metric("def_interceptions", "SUM(def_interceptions)", "Defensive interceptions"),
    _metric("fumbles_recovered", "SUM(fumbles_recovered)", "Fumbles recovered"),
    _metric("touchdowns_allowed", "SUM(touchdowns_allowed)", "Touchdowns allowed"),
    _metric(
        "net_epa",
        "(SUM(epa) / NULLIF(SUM(off_epa_plays), 0)) - (SUM(epa_allowed) / NULLIF(SUM(def_epa_plays), 0))",
        "Net EPA",
        description="Offensive EPA per play minus defensive EPA per play.",
        d3format="+.3f",
    ),
    _metric("scored_games", "COUNT(*)", "Scored games"),
    _metric("points_for", "SUM(points_for)", "Points for"),
    _metric("points_against", "SUM(points_against)", "Points against"),
    _metric(
        "point_diff",
        "SUM(points_for) - SUM(points_against)",
        "Point differential",
        d3format="+,.0f",
    ),
    _metric("ppg", "SUM(points_for) / NULLIF(COUNT(*), 0)", "Points per game", d3format=".1f"),
    _metric(
        "papg",
        "SUM(points_against) / NULLIF(COUNT(*), 0)",
        "Points against per game",
        d3format=".1f",
    ),
    _metric(
        "wins",
        "SUM(CASE WHEN points_for > points_against THEN 1 ELSE 0 END)",
        "Wins",
    ),
    _metric(
        "losses",
        "SUM(CASE WHEN points_for < points_against THEN 1 ELSE 0 END)",
        "Losses",
    ),
    _metric(
        "ties",
        "SUM(CASE WHEN points_for = points_against THEN 1 ELSE 0 END)",
        "Ties",
    ),
    _metric(
        "win_pct",
        "SUM(CASE WHEN points_for > points_against THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0)",
        "Win percentage",
        d3format=".1%",
    ),
)

PLAYER_GAME_METRICS: tuple[DatasetMetric, ...] = (
    _metric("player_off_games", "COUNT(*)", "Player games"),
    _metric("dropbacks", "SUM(dropbacks)", "Dropbacks"),
    _metric("attempts", "SUM(attempts)", "Attempts"),
    _metric("completions", "SUM(completions)", "Completions"),
    _metric(
        "completion_pct",
        "SUM(completions) / NULLIF(SUM(attempts), 0)",
        "Completion percentage",
        d3format=".1%",
    ),
    _metric("player_passing_yards", "SUM(passing_yards)", "Passing yards"),
    _metric("passing_tds", "SUM(passing_tds)", "Passing touchdowns"),
    _metric("passing_interceptions", "SUM(passing_interceptions)", "Interceptions thrown"),
    _metric("sacks_suffered", "SUM(sacks_suffered)", "Sacks suffered"),
    _metric("passing_epa", "SUM(passing_epa)", "Passing EPA"),
    _metric(
        "epa_per_dropback",
        "SUM(passing_epa) / NULLIF(SUM(dropbacks), 0)",
        "EPA per dropback",
        d3format="+.3f",
    ),
    _metric("carries", "SUM(carries)", "Carries"),
    _metric("player_rushing_yards", "SUM(rushing_yards)", "Rushing yards"),
    _metric("rushing_tds", "SUM(rushing_tds)", "Rushing touchdowns"),
    _metric(
        "yards_per_carry",
        "SUM(rushing_yards) / NULLIF(SUM(carries), 0)",
        "Yards per carry",
        d3format=".2f",
    ),
    _metric("rushing_epa", "SUM(rushing_epa)", "Rushing EPA"),
    _metric(
        "epa_per_carry",
        "SUM(rushing_epa) / NULLIF(SUM(carries), 0)",
        "EPA per carry",
        d3format="+.3f",
    ),
    _metric("targets", "SUM(targets)", "Targets"),
    _metric("receptions", "SUM(receptions)", "Receptions"),
    _metric("player_receiving_yards", "SUM(receiving_yards)", "Receiving yards"),
    _metric("receiving_tds", "SUM(receiving_tds)", "Receiving touchdowns"),
    _metric(
        "yards_per_target",
        "SUM(receiving_yards) / NULLIF(SUM(targets), 0)",
        "Yards per target",
        d3format=".2f",
    ),
    _metric("receiving_epa", "SUM(receiving_epa)", "Receiving EPA"),
    _metric(
        "epa_per_target",
        "SUM(receiving_epa) / NULLIF(SUM(targets), 0)",
        "EPA per target",
        d3format="+.3f",
    ),
    _metric("fumbles_lost", "SUM(fumbles_lost)", "Fumbles lost"),
    _metric("player_def_games", "COUNT(*)", "Defensive games"),
    _metric(
        "tackles",
        "SUM(tackles)",
        "Tackles",
        description="Solo tackles plus tackles with an assist. Does not include assisted_tackles.",
    ),
    _metric("assisted_tackles", "SUM(assisted_tackles)", "Assisted tackles"),
    _metric("tackles_for_loss", "SUM(tackles_for_loss)", "Tackles for loss"),
    _metric("player_sacks", "SUM(player_sacks)", "Sacks"),
    _metric("qb_hits", "SUM(qb_hits)", "QB hits"),
    _metric("player_interceptions", "SUM(player_interceptions)", "Interceptions"),
    _metric("passes_defended", "SUM(passes_defended)", "Passes defended"),
    _metric("fumbles_forced", "SUM(fumbles_forced)", "Fumbles forced"),
    _metric("player_fumbles_recovered", "SUM(player_fumbles_recovered)", "Fumbles recovered"),
)

TEAM_SEASON_METRICS: tuple[DatasetMetric, ...] = (
    _metric("season_games", "SUM(games)", "Season games"),
    _metric("season_wins", "SUM(wins)", "Season wins"),
    _metric("season_losses", "SUM(losses)", "Season losses"),
    _metric("season_ties", "SUM(ties)", "Season ties"),
    _metric("season_points_for", "SUM(points_for)", "Season points for"),
    _metric("season_points_against", "SUM(points_against)", "Season points against"),
    _metric("season_point_diff", "SUM(point_diff)", "Season point differential", d3format="+,.0f"),
    _metric("season_takeaways", "SUM(takeaways)", "Season takeaways"),
)

TEAM_WEEK_METRICS: tuple[DatasetMetric, ...] = (
    _metric("week_off_epa_per_play", "AVG(off_epa_per_play)", "Weekly offensive EPA per play", d3format="+.3f"),
    _metric("week_def_epa_per_play", "AVG(def_epa_per_play)", "Weekly defensive EPA per play", d3format="+.3f"),
    _metric("week_net_epa", "AVG(net_epa)", "Weekly net EPA", d3format="+.3f"),
)

GAME_METRICS: tuple[DatasetMetric, ...] = (
    _metric("games", "COUNT(*)", "Games"),
    _metric("home_points", "SUM(home_score)", "Home points"),
    _metric("away_points", "SUM(away_score)", "Away points"),
)

GAME_LINE_METRICS: tuple[DatasetMetric, ...] = (
    _metric("listed_games", "COUNT(DISTINCT COALESCE(game_id, odds_event_id))", "Listed games"),
    _metric("avg_spread_line", "AVG(spread_line)", "Average spread"),
    _metric("avg_total_line", "AVG(total_line)", "Average total"),
)

GRADE_METRICS: tuple[DatasetMetric, ...] = (
    _metric("graded_games", "COUNT(*)", "Graded games"),
    _metric(
        "spread_decisions",
        "SUM(CASE WHEN spread_push IS NOT TRUE THEN 1 ELSE 0 END)",
        "Spread decisions",
    ),
    _metric(
        "spread_correct_count",
        "SUM(CASE WHEN spread_push IS NOT TRUE AND spread_correct THEN 1 ELSE 0 END)",
        "Spread correct",
    ),
    _metric(
        "ats_rate",
        "SUM(CASE WHEN spread_push IS NOT TRUE AND spread_correct THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN spread_push IS NOT TRUE THEN 1 ELSE 0 END), 0)",
        "ATS rate",
        d3format=".1%",
    ),
    _metric(
        "total_decisions",
        "SUM(CASE WHEN total_push IS NOT TRUE THEN 1 ELSE 0 END)",
        "Total decisions",
    ),
    _metric(
        "total_correct_count",
        "SUM(CASE WHEN total_push IS NOT TRUE AND total_correct THEN 1 ELSE 0 END)",
        "Total correct",
    ),
    _metric(
        "ou_rate",
        "SUM(CASE WHEN total_push IS NOT TRUE AND total_correct THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN total_push IS NOT TRUE THEN 1 ELSE 0 END), 0)",
        "Over/under rate",
        d3format=".1%",
    ),
)

NFELO_METRICS: tuple[DatasetMetric, ...] = (
    _metric("avg_nfelo", "AVG(nfelo)", "Average nfelo"),
    _metric("avg_nfelo_base", "AVG(nfelo_base)", "Average nfelo base"),
    _metric("avg_qb_adj", "AVG(qb_adj)", "Average QB adjustment"),
)

ROSTER_FORM_METRICS: tuple[DatasetMetric, ...] = (
    _metric("prior_games", "SUM(prior_games)", "Prior games"),
    _metric("dropbacks", "SUM(dropbacks)", "Dropbacks"),
    _metric("attempts", "SUM(attempts)", "Attempts"),
    _metric("completions", "SUM(completions)", "Completions"),
    _metric(
        "completion_pct",
        "SUM(completions) / NULLIF(SUM(attempts), 0)",
        "Completion percentage",
        d3format=".1%",
    ),
    _metric("player_passing_yards", "SUM(passing_yards)", "Passing yards"),
    _metric("passing_epa", "SUM(passing_epa)", "Passing EPA"),
    _metric(
        "epa_per_dropback",
        "SUM(passing_epa) / NULLIF(SUM(dropbacks), 0)",
        "EPA per dropback",
        d3format="+.3f",
    ),
    _metric("carries", "SUM(carries)", "Carries"),
    _metric("player_rushing_yards", "SUM(rushing_yards)", "Rushing yards"),
    _metric(
        "yards_per_carry",
        "SUM(rushing_yards) / NULLIF(SUM(carries), 0)",
        "Yards per carry",
        d3format=".2f",
    ),
    _metric("rushing_epa", "SUM(rushing_epa)", "Rushing EPA"),
    _metric(
        "epa_per_carry",
        "SUM(rushing_epa) / NULLIF(SUM(carries), 0)",
        "EPA per carry",
        d3format="+.3f",
    ),
    _metric("targets", "SUM(targets)", "Targets"),
    _metric("receptions", "SUM(receptions)", "Receptions"),
    _metric("player_receiving_yards", "SUM(receiving_yards)", "Receiving yards"),
    _metric(
        "yards_per_target",
        "SUM(receiving_yards) / NULLIF(SUM(targets), 0)",
        "Yards per target",
        d3format=".2f",
    ),
    _metric("receiving_epa", "SUM(receiving_epa)", "Receiving EPA"),
    _metric(
        "epa_per_target",
        "SUM(receiving_epa) / NULLIF(SUM(targets), 0)",
        "EPA per target",
        d3format="+.3f",
    ),
    _metric("tackles", "SUM(tackles)", "Tackles"),
    _metric("assisted_tackles", "SUM(assisted_tackles)", "Assisted tackles"),
    _metric("player_sacks", "SUM(player_sacks)", "Sacks"),
    _metric("player_interceptions", "SUM(player_interceptions)", "Interceptions"),
    _metric("passes_defended", "SUM(passes_defended)", "Passes defended"),
)

DATASET_METRICS: dict[str, tuple[DatasetMetric, ...]] = {
    "sem_team_game": TEAM_GAME_METRICS,
    "sem_player_game": PLAYER_GAME_METRICS,
    "sem_team_season": TEAM_SEASON_METRICS,
    "sem_team_week": TEAM_WEEK_METRICS,
    "sem_game": GAME_METRICS,
    "sem_game_line": GAME_LINE_METRICS,
    "sem_prediction_grade": GRADE_METRICS,
    "sem_nfelo_rating": NFELO_METRICS,
    "sem_game_roster_form": ROSTER_FORM_METRICS,
}


def metric_names(dataset: str) -> tuple[str, ...]:
    return tuple(item["metric_name"] for item in DATASET_METRICS.get(dataset, ()))
