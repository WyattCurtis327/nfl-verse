from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from analytics.dbt_run import run_dbt
from common import ROOT
from tests.test_semantic_views import _pbp, _rosters, _schedules
from tests.warehouse import build_from_frames


SCORE_METRICS = {
    "scored_games",
    "points_for",
    "points_against",
    "point_diff",
    "ppg",
    "papg",
    "wins",
    "losses",
    "ties",
    "win_pct",
    "games",
    "home_points",
    "away_points",
}


def _fusion_dbt() -> Path | None:
    path = Path.home() / ".local" / "bin" / "dbt.exe"
    return path if path.exists() else None


def test_fusion_keeps_score_metrics_with_schedules_only(tmp_path: Path) -> None:
    dbt = _fusion_dbt()
    if dbt is None:
        pytest.skip("dbt Fusion is not installed")
    result = subprocess.run(
        [
            str(dbt),
            "list",
            "--project-dir",
            str(ROOT),
            "--profiles-dir",
            str(ROOT),
            "--target",
            "host",
            "--target-path",
            str(tmp_path),
            "--resource-type",
            "metric",
            "--vars",
            json.dumps({"has_schedules": True}),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        env={**os.environ, "DBT_PROFILES_DIR": str(ROOT)},
    )
    output = f"{result.stdout}\n{result.stderr}"
    assert result.returncode == 0, output
    names = {
        line.strip().removeprefix("metric:nflverse.")
        for line in result.stdout.splitlines()
        if line.strip().startswith("metric:")
    }
    assert names == SCORE_METRICS, output


def test_fusion_does_not_orphan_metrics_when_sources_are_disabled() -> None:
    dbt = _fusion_dbt()
    if dbt is None:
        pytest.skip("dbt Fusion is not installed")
    result = subprocess.run(
        [
            str(dbt),
            "list",
            "--project-dir",
            str(ROOT),
            "--profiles-dir",
            str(ROOT),
            "--target",
            "host",
            "--resource-type",
            "metric",
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        env={**os.environ, "DBT_PROFILES_DIR": str(ROOT)},
    )
    output = f"{result.stdout}\n{result.stderr}"
    assert "dbt1048" not in output, output
    assert "DependencyNotFound" not in output, output


def _metric_names() -> list[str]:
    manifest = ROOT / "target" / "semantic_manifest.json"
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    metrics = payload.get("metrics") or []
    if not metrics and isinstance(payload.get("semantic_manifest"), dict):
        metrics = payload["semantic_manifest"].get("metrics") or []
    names: list[str] = []
    for metric in metrics:
        if isinstance(metric, dict) and metric.get("name"):
            names.append(metric["name"])
    return names


def test_schedules_only_keeps_score_metrics(tmp_path: Path) -> None:
    run_dbt(
        tmp_path / "warehouse.duckdb",
        tmp_path,
        command="parse",
        extra_vars={"has_schedules": True},
    )
    assert set(_metric_names()) == SCORE_METRICS


def test_metricflow_defines_team_and_player_metrics(tmp_path: Path) -> None:
    run_dbt(
        tmp_path / "warehouse.duckdb",
        tmp_path,
        command="parse",
        extra_vars={
            "has_pbp": True,
            "has_schedules": True,
            "has_rosters": True,
            "has_prediction_grades": True,
            "has_nfelo_ratings": True,
            "has_live_odds": True,
        },
    )
    names = _metric_names()
    for metric in (
        "off_epa_per_play",
        "def_epa_per_play",
        "net_epa",
        "points_for",
        "point_diff",
        "epa_per_dropback",
        "tackles",
        "assisted_tackles",
        "player_sacks",
        "wins",
        "season_wins",
        "week_net_epa",
        "ats_rate",
        "avg_nfelo",
        "listed_games",
    ):
        assert metric in names, metric


def test_team_game_rates_are_sums_not_averages(tmp_path: Path) -> None:
    con = build_from_frames(
        tmp_path,
        pbp=_pbp(),
        schedules=_schedules(),
        rosters=_rosters(),
    )
    try:
        off = con.execute(
            """
            SELECT SUM(epa) / SUM(off_epa_plays)
            FROM fact_team_game
            WHERE team = 'SEA' AND game_type = 'REG'
            """
        ).fetchone()[0]
        assert abs(off - 0.25) < 1e-9
        season = con.execute(
            """
            SELECT off_epa_per_play, def_epa_per_play, net_epa
            FROM fact_team_season
            WHERE team = 'SEA'
            """
        ).fetchone()
        assert abs(season[0] - 0.25) < 1e-9
        assert abs(season[2] - (season[0] - season[1])) < 1e-9
    finally:
        con.close()


def test_player_rates_and_tackles_exclude_assists(tmp_path: Path) -> None:
    con = build_from_frames(
        tmp_path,
        pbp=_pbp(),
        schedules=_schedules(),
        rosters=_rosters(),
    )
    try:
        passing = con.execute(
            """
            SELECT
                COALESCE(full_name, player_name) AS player,
                SUM(dropbacks) AS dropbacks,
                SUM(passing_epa) / NULLIF(SUM(dropbacks), 0) AS epa_per_dropback
            FROM fact_player_game
            WHERE player_id = '00-QB' AND game_type = 'REG'
            GROUP BY 1
            """
        ).df().iloc[0]
        assert passing["player"] == "Patrick Test"
        assert passing["dropbacks"] == 1
        assert abs(passing["epa_per_dropback"] - 0.5) < 1e-9
        defense = con.execute(
            """
            SELECT SUM(tackles) AS tackles,
                   SUM(assisted_tackles) AS assisted_tackles,
                   SUM(player_sacks) AS sacks
            FROM fact_player_game
            WHERE player_id = '00-D1'
            """
        ).df().iloc[0]
        assert defense["tackles"] == 2
        assert defense["assisted_tackles"] == 0
        assert defense["sacks"] == 0.5
    finally:
        con.close()


def test_semantic_player_game_exposes_current_and_game_team(tmp_path: Path) -> None:
    con = build_from_frames(
        tmp_path,
        pbp=_pbp(),
        schedules=_schedules(),
        rosters=_rosters(),
    )
    try:
        row = con.execute(
            """
            SELECT game_team, current_team, current_team_key
            FROM sem_player_game
            WHERE player_id = '00-QB' AND game_type = 'REG'
            """
        ).fetchone()
        assert row[0] == "SEA"
        assert row[1] == "KC"
        assert row[2] == "KC"
        current = con.execute(
            "SELECT current_team FROM dim_player WHERE player_id = '00-QB'"
        ).fetchone()[0]
        assert current == "KC"
        off = con.execute(
            """
            SELECT SUM(epa) / SUM(off_epa_plays)
            FROM sem_team_game
            WHERE team = 'SEA' AND game_type = 'REG'
            """
        ).fetchone()[0]
        assert abs(off - 0.25) < 1e-9
        label = con.execute(
            """
            SELECT game_label
            FROM sem_team_game
            WHERE game_id = '2025_01_SF_SEA' AND team = 'SEA'
            """
        ).fetchone()[0]
        assert label == "SF at SEA"
    finally:
        con.close()


def test_dataset_metrics_match_metricflow_ratio_names() -> None:
    from analytics.semantic_metrics import DATASET_METRICS, metric_names

    team = {item["metric_name"]: item["expression"] for item in DATASET_METRICS["sem_team_game"]}
    assert "SUM(epa) / NULLIF(SUM(off_epa_plays), 0)" == team["off_epa_per_play"]
    assert "SUM(epa_allowed) / NULLIF(SUM(def_epa_plays), 0)" == team["def_epa_per_play"]
    assert "-1.0 * SUM(epa_allowed) / NULLIF(SUM(def_epa_plays), 0)" == team["def_epa_saved"]
    player = metric_names("sem_player_game")
    assert "epa_per_dropback" in player
    assert "tackles" in player
    grades = {item["metric_name"]: item["expression"] for item in DATASET_METRICS["sem_prediction_grade"]}
    assert "ats_rate" in grades
    assert "NULLIF" in grades["ats_rate"]


def test_roster_form_metrics_match_metricflow_ratio_names():
    from analytics.semantic_metrics import DATASET_METRICS

    form = {item["metric_name"]: item["expression"] for item in DATASET_METRICS["sem_game_roster_form"]}
    assert form["epa_per_dropback"] == "SUM(passing_epa) / NULLIF(SUM(dropbacks), 0)"
    assert form["yards_per_carry"] == "SUM(rushing_yards) / NULLIF(SUM(carries), 0)"
    assert form["yards_per_target"] == "SUM(receiving_yards) / NULLIF(SUM(targets), 0)"


def test_missing_sources_leave_team_score_absent(tmp_path: Path) -> None:
    con = build_from_frames(tmp_path)
    try:
        assert con.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'fact_team_game'"
        ).fetchone()[0] == 0
    finally:
        con.close()
