from __future__ import annotations

import re
from pathlib import Path

from common import ROOT

CONSUMER_GLOBS = (
    "analytics/*.py",
    "predictions/**/*.py",
    "app/**/*.py",
    "superset/seed_dashboards.py",
    "superset/_check_charts.py",
    "weekly/*.py",
    "fantasy/*.py",
)

SUPERSET_GLOBS = (
    "superset/seed_dashboards.py",
    "superset/_check_charts.py",
)

GOLD_TABLE = re.compile(r"\b((?:fact|dim)_[a-z0-9_]+)\b")

SILVER_NAME = re.compile(r"\bslv_[a-z0-9_]+")
LEGACY_FROM = re.compile(
    r"\bFROM\s+(pbp|schedules|rosters|team_offense|team_defense|player_offense|"
    r"player_defense|explore_points|explore_net|weekly_net|team_season|"
    r"board_picks|unit_flags|live_odds|game_predictions|prediction_grades|"
    r"closing_lines)\b",
    re.IGNORECASE,
)


def _consumer_files() -> list[Path]:
    files: list[Path] = []
    for pattern in CONSUMER_GLOBS:
        files.extend(ROOT.glob(pattern))
    return [path for path in files if path.is_file() and "__pycache__" not in path.parts]


def test_consumers_do_not_name_silver_or_legacy_views():
    violations: list[str] = []
    for path in _consumer_files():
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT).as_posix()
        for match in SILVER_NAME.finditer(text):
            violations.append(f"{rel}: {match.group(0)}")
        for match in LEGACY_FROM.finditer(text):
            violations.append(f"{rel}: FROM {match.group(1)}")
    assert violations == []


def test_superset_reads_semantic_views_not_gold():
    violations: list[str] = []
    for pattern in SUPERSET_GLOBS:
        for path in ROOT.glob(pattern):
            text = path.read_text(encoding="utf-8")
            rel = path.relative_to(ROOT).as_posix()
            for match in GOLD_TABLE.finditer(text):
                violations.append(f"{rel}: {match.group(1)}")
    assert violations == []
