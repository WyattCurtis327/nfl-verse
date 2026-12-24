# Analytics Interface Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a local FastAPI + React analytics UI on `data/nflverse.duckdb` with Explore, Board, Recommendations, SQL, and a pipeline bar that runs the existing CLIs.

**Architecture:** Shared warehouse SQL and recommendation rules live in `analytics/` (read-only DuckDB). FastAPI in `app/` is a thin HTTP layer plus a one-at-a-time subprocess job runner. React in `web/` talks JSON only. `analysis.ipynb` imports `analytics/` so notebook SQL cannot drift.

**Tech Stack:** Python 3.12, DuckDB, pandas, FastAPI, uvicorn, pytest, Vite, React, TypeScript, Plotly (`plotly.js-dist-min`).

**Spec:** `docs/superpowers/specs/2026-08-22-analytics-interface-design.md`

**Git:** This workspace is not a git repository. Skip every Commit step unless `.git` exists. If it does, commit as written.

Run tests with `.\.venv\Scripts\python.exe -m pytest ...` from the repo root.

Do **not** put FastAPI under `api/` — that package is the nflverse downloaders.

---

## File map

| File | Responsibility |
|---|---|
| `analytics/__init__.py` | Package exports |
| `analytics/types.py` | `TableResult` |
| `analytics/db.py` | Read-only connect, `view_exists`, cache, JSON row helper, reason map |
| `analytics/meta.py` | Stats season, board week, bookmakers, view inventory |
| `analytics/queries.py` | Points, EPA, net, odds, picks, grades |
| `analytics/recommendations.py` | Plays + team/unit flags |
| `analytics/sql_sandbox.py` | SELECT/WITH/DESCRIBE/SHOW only |
| `app/__init__.py` | Empty |
| `app/jobs.py` | One subprocess at a time; status JSON + log |
| `app/main.py` | FastAPI app, CORS, routes, static `web/dist` |
| `web/` | Vite + React SPA |
| `tests/conftest.py` | In-memory DuckDB fixture |
| `tests/test_analytics_db.py` | view_exists, cache, reasons |
| `tests/test_analytics_meta.py` | stats season / board week |
| `tests/test_analytics_queries.py` | Explore + board queries |
| `tests/test_analytics_recommendations.py` | Plays + flags |
| `tests/test_sql_sandbox.py` | Allow/deny + row cap |
| `tests/test_jobs.py` | 409, failed, success clears cache |
| `tests/test_app_api.py` | TestClient: meta, explore, SQL 400, jobs 409, 503 |
| `analysis.ipynb` | Call `analytics/` instead of inline SQL |
| `requirements.txt` | Add fastapi, uvicorn, pydantic |
| `README.md` | How to run the UI |

Do not reimplement `update.py`, `predict.py`, `grade.py`, or `setup_duckdb.py`. Do not add a PBP download button.

---

### Task 1: TableResult, view_exists, cache, reasons

**Files:**
- Create: `analytics/__init__.py`
- Create: `analytics/types.py`
- Create: `analytics/db.py`
- Create: `tests/conftest.py`
- Create: `tests/warehouse.py`
- Create: `tests/test_analytics_db.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/warehouse.py
from __future__ import annotations

import duckdb
import pandas as pd


def register_table(con: duckdb.DuckDBPyConnection, name: str, frame: pd.DataFrame) -> None:
    con.register("_tmp", frame)
    con.execute(f"CREATE TABLE {name} AS SELECT * FROM _tmp")
    con.unregister("_tmp")
```

```python
# tests/conftest.py
from __future__ import annotations

import duckdb
import pytest


@pytest.fixture
def mem() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    yield con
    con.close()
```

```python
# tests/test_analytics_db.py
import pandas as pd
import pytest

from analytics.db import VIEW_REASONS, QueryCache, missing_reason, rows_payload, view_exists


def test_view_exists_false_when_missing(mem):
    assert view_exists(mem, "schedules") is False


def test_view_exists_true_for_table(mem):
    mem.execute("CREATE TABLE schedules AS SELECT 1 AS x")
    assert view_exists(mem, "schedules") is True


def test_missing_reason_maps_view_name():
    assert VIEW_REASONS["game_predictions"] == "no_predictions"
    assert VIEW_REASONS["prediction_grades"] == "no_grades"
    assert VIEW_REASONS["live_odds"] == "no_live_odds"


def test_missing_reason_returns_first_absent(mem):
    mem.execute("CREATE TABLE schedules AS SELECT 1 AS x")
    assert missing_reason(mem, "schedules", "pbp") == "no_pbp"


def test_query_cache_get_set_clear():
    cache = QueryCache()
    assert cache.get(("points", 2025, None)) is None
    cache.set(("points", 2025, None), [1])
    assert cache.get(("points", 2025, None)) == [1]
    cache.clear()
    assert cache.get(("points", 2025, None)) is None


def test_rows_payload_replaces_nan():
    frame = pd.DataFrame([{"team": "SEA", "ppg": float("nan")}])
    rows = rows_payload(frame)
    assert rows == [{"team": "SEA", "ppg": None}]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_analytics_db.py -v`

Expected: FAIL with `ModuleNotFoundError: analytics`

- [ ] **Step 3: Minimal implementation**

```python
# analytics/__init__.py
"""Warehouse queries and recommendation rules shared by the UI and notebook."""
```

```python
# analytics/types.py
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class TableResult:
    frame: pd.DataFrame
    reason: str | None = None
```

```python
# analytics/db.py
from __future__ import annotations

from typing import Any

import duckdb
import pandas as pd

from common import DB_PATH

VIEW_REASONS: dict[str, str] = {
    "pbp": "no_pbp",
    "schedules": "no_schedules",
    "live_odds": "no_live_odds",
    "game_predictions": "no_predictions",
    "prediction_grades": "no_grades",
}

WAREHOUSE_VIEWS: tuple[str, ...] = (
    "pbp",
    "schedules",
    "rosters",
    "closing_lines",
    "live_odds",
    "live_lines",
    "nfelo_ratings",
    "nfelo_games",
    "game_predictions",
    "prediction_grades",
)


def connect_readonly() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(DB_PATH), read_only=True)


def view_exists(con: duckdb.DuckDBPyConnection, name: str) -> bool:
    row = con.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?",
        [name],
    ).fetchone()
    return bool(row and row[0])


def missing_reason(con: duckdb.DuckDBPyConnection, *names: str) -> str | None:
    for name in names:
        if not view_exists(con, name):
            return VIEW_REASONS.get(name, f"no_{name}")
    return None


def rows_payload(frame: pd.DataFrame) -> list[dict[str, Any]]:
    if frame is None or frame.empty:
        return []
    clean = frame.where(frame.notna(), None)
    return clean.to_dict(orient="records")


class QueryCache:
    def __init__(self) -> None:
        self._data: dict[tuple, Any] = {}

    def get(self, key: tuple) -> Any:
        return self._data.get(key)

    def set(self, key: tuple, value: Any) -> None:
        self._data[key] = value

    def clear(self) -> None:
        self._data.clear()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_analytics_db.py -v`

Expected: PASS (6 tests)

- [ ] **Step 5: Commit** (skip if no `.git`)

```bash
git add analytics tests/conftest.py tests/test_analytics_db.py
git commit -m "feat: add analytics db helpers and query cache"
```

---

### Task 2: Meta — stats season, board week, bookmakers, inventory

**Files:**
- Create: `analytics/meta.py`
- Create: `tests/test_analytics_meta.py`
- Modify: `tests/conftest.py` — add `tiny_schedules` helper usage in the new test file (inline frames are fine)

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_analytics_meta.py
import pandas as pd

from analytics.meta import board_season_week, bookmakers, stats_season, view_inventory, warehouse_meta
from tests.warehouse import register_table


def test_stats_season_is_latest_with_final_scores(mem):
    register_table(
        mem,
        "schedules",
        pd.DataFrame(
            [
                {"season": 2025, "week": 18, "game_type": "REG", "home_score": 20, "away_score": 17},
                {"season": 2026, "week": 1, "game_type": "REG", "home_score": None, "away_score": None},
                {"season": 2025, "week": 1, "game_type": "PRE", "home_score": 10, "away_score": 7},
            ]
        ),
    )
    assert stats_season(mem) == 2025


def test_board_season_week_uses_max_season_unplayed(mem):
    register_table(
        mem,
        "schedules",
        pd.DataFrame(
            [
                {
                    "season": 2026,
                    "week": 1,
                    "game_type": "REG",
                    "home_score": None,
                    "away_score": None,
                    "home_team": "SEA",
                    "away_team": "SF",
                },
                {
                    "season": 2026,
                    "week": 2,
                    "game_type": "REG",
                    "home_score": None,
                    "away_score": None,
                    "home_team": "KC",
                    "away_team": "LAC",
                },
            ]
        ),
    )
    assert board_season_week(mem) == (2026, 1)


def test_bookmakers_sorted(mem):
    register_table(
        mem,
        "live_odds",
        pd.DataFrame([{"bookmaker": "fanduel"}, {"bookmaker": "draftkings"}]),
    )
    assert bookmakers(mem) == ["draftkings", "fanduel"]


def test_view_inventory_missing_is_none(mem):
    register_table(mem, "schedules", pd.DataFrame([{"season": 2025}]))
    inv = view_inventory(mem)
    assert inv["schedules"] == 1
    assert inv["pbp"] is None


def test_warehouse_meta_shape(mem):
    register_table(
        mem,
        "schedules",
        pd.DataFrame(
            [
                {
                    "season": 2025,
                    "week": 1,
                    "game_type": "REG",
                    "home_score": 21,
                    "away_score": 17,
                    "home_team": "SEA",
                    "away_team": "SF",
                }
            ]
        ),
    )
    meta = warehouse_meta(mem)
    assert "stats_season" in meta
    assert "board_season" in meta
    assert "board_week" in meta
    assert "bookmakers" in meta
    assert "views" in meta
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_analytics_meta.py -v`

Expected: FAIL with `ModuleNotFoundError: analytics.meta`

- [ ] **Step 3: Minimal implementation**

```python
# analytics/meta.py
from __future__ import annotations

from typing import Any

import duckdb
import pandas as pd

from analytics.db import WAREHOUSE_VIEWS, view_exists
from predictions.simulation import GAME_TYPES_REG_PLAYOFF, infer_next_week


def stats_season(con: duckdb.DuckDBPyConnection) -> int | None:
    if not view_exists(con, "schedules"):
        return None
    row = con.execute(
        """
        SELECT MAX(season)
        FROM schedules
        WHERE home_score IS NOT NULL AND away_score IS NOT NULL
          AND game_type IN ('REG', 'WC', 'DIV', 'CON', 'SB')
        """
    ).fetchone()
    if not row or row[0] is None:
        return None
    return int(row[0])


def board_season_week(con: duckdb.DuckDBPyConnection) -> tuple[int | None, int | None]:
    if not view_exists(con, "schedules"):
        return None, None
    sched = con.sql("SELECT * FROM schedules").df()
    if sched.empty or "season" not in sched.columns:
        return None, None
    season = int(sched["season"].max())
    week = infer_next_week(sched, season=season)
    return season, week


def bookmakers(con: duckdb.DuckDBPyConnection) -> list[str]:
    if not view_exists(con, "live_odds"):
        return []
    frame = con.sql(
        "SELECT DISTINCT bookmaker FROM live_odds WHERE bookmaker IS NOT NULL ORDER BY 1"
    ).df()
    return [str(v) for v in frame["bookmaker"].tolist()]


def view_inventory(con: duckdb.DuckDBPyConnection) -> dict[str, int | None]:
    out: dict[str, int | None] = {}
    for name in WAREHOUSE_VIEWS:
        if not view_exists(con, name):
            out[name] = None
        else:
            out[name] = int(con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
    return out


def warehouse_meta(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    season, week = board_season_week(con)
    return {
        "stats_season": stats_season(con),
        "board_season": season,
        "board_week": week,
        "bookmakers": bookmakers(con),
        "views": view_inventory(con),
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_analytics_meta.py tests/test_analytics_db.py -v`

Expected: PASS

- [ ] **Step 5: Commit** (skip if no `.git`)

```bash
git add analytics/meta.py tests/test_analytics_meta.py
git commit -m "feat: add warehouse meta (stats season, board week)"
```

---

### Task 3: Explore queries — points, offense, defense, net

**Files:**
- Create: `analytics/queries.py`
- Create: `tests/test_analytics_queries.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_analytics_queries.py
import pandas as pd

from analytics.queries import defense_epa, net_unit, offense_epa, team_points
from tests.warehouse import register_table


def _schedules() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "game_id": "2025_01_SF_SEA",
                "season": 2025,
                "week": 1,
                "game_type": "REG",
                "home_team": "SEA",
                "away_team": "SF",
                "home_score": 24,
                "away_score": 17,
            },
            {
                "game_id": "2025_02_SEA_LA",
                "season": 2025,
                "week": 2,
                "game_type": "REG",
                "home_team": "LA",
                "away_team": "SEA",
                "home_score": 10,
                "away_score": 20,
            },
        ]
    )


def _pbp() -> pd.DataFrame:
    rows = []
    for game_id, posteam, defteam, epa, play_type, success, yards in [
        ("2025_01_SF_SEA", "SEA", "SF", 0.4, "pass", 1, 12),
        ("2025_01_SF_SEA", "SF", "SEA", -0.2, "run", 0, 1),
        ("2025_02_SEA_LA", "SEA", "LA", 0.3, "run", 1, 8),
        ("2025_02_SEA_LA", "LA", "SEA", -0.1, "pass", 0, 2),
    ]:
        rows.append(
            {
                "game_id": game_id,
                "season": 2025,
                "posteam": posteam,
                "defteam": defteam,
                "epa": epa,
                "play_type": play_type,
                "success": success,
                "yards_gained": yards,
                "passing_yards": yards if play_type == "pass" else 0,
                "rushing_yards": yards if play_type == "run" else 0,
                "interception": 0,
                "sack": 0,
                "touchdown": 0,
                "fumble_lost": 0,
            }
        )
    return pd.DataFrame(rows)


def test_team_points_full_season(mem):
    register_table(mem, "schedules", _schedules())
    result = team_points(mem, 2025)
    assert result.reason is None
    sea = result.frame.set_index("team").loc["SEA"]
    assert int(sea["games"]) == 2
    assert sea["points_for"] == 44
    assert list(result.frame.columns) == [
        "team",
        "games",
        "points_for",
        "points_against",
        "point_diff",
        "ppg",
        "papg",
    ]


def test_team_points_through_week_1(mem):
    register_table(mem, "schedules", _schedules())
    result = team_points(mem, 2025, week=1)
    sea = result.frame.set_index("team").loc["SEA"]
    assert int(sea["games"]) == 1
    assert sea["points_for"] == 24


def test_team_points_missing_schedules(mem):
    result = team_points(mem, 2025)
    assert result.reason == "no_schedules"
    assert result.frame.empty


def test_offense_epa_higher_better(mem):
    register_table(mem, "schedules", _schedules())
    register_table(mem, "pbp", _pbp())
    result = offense_epa(mem, 2025)
    assert result.reason is None
    sea = result.frame.set_index("team").loc["SEA"]
    assert sea["off_epa_per_play"] > 0
    assert "pass_epa_per_play" in result.frame.columns


def test_defense_epa_lower_better(mem):
    register_table(mem, "schedules", _schedules())
    register_table(mem, "pbp", _pbp())
    result = defense_epa(mem, 2025)
    sea = result.frame.set_index("team").loc["SEA"]
    assert "def_epa_per_play" in result.frame.columns
    assert sea["def_epa_per_play"] < 0


def test_net_unit_joins_three_tables(mem):
    register_table(mem, "schedules", _schedules())
    register_table(mem, "pbp", _pbp())
    result = net_unit(mem, 2025)
    assert result.reason is None
    cols = list(result.frame.columns)
    assert cols == [
        "team",
        "off_epa_per_play",
        "def_epa_per_play",
        "net_epa",
        "ppg",
        "papg",
        "point_diff",
    ]
    sea = result.frame.set_index("team").loc["SEA"]
    assert sea["net_epa"] == sea["off_epa_per_play"] - sea["def_epa_per_play"]


def test_offense_missing_pbp(mem):
    register_table(mem, "schedules", _schedules())
    result = offense_epa(mem, 2025)
    assert result.reason == "no_pbp"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_analytics_queries.py::test_team_points_full_season -v`

Expected: FAIL with `ModuleNotFoundError: analytics.queries` (or import error)

- [ ] **Step 3: Implement Explore queries**

```python
# analytics/queries.py
from __future__ import annotations

import pandas as pd
import duckdb

from analytics.db import missing_reason
from analytics.types import TableResult

POINTS_SQL = """
WITH games AS (
    SELECT home_team AS team, home_score AS points_for, away_score AS points_against
    FROM schedules
    WHERE season = ?
      AND game_type = 'REG'
      AND home_score IS NOT NULL
      AND away_score IS NOT NULL
      AND (? IS NULL OR week <= ?)
    UNION ALL
    SELECT away_team AS team, away_score AS points_for, home_score AS points_against
    FROM schedules
    WHERE season = ?
      AND game_type = 'REG'
      AND home_score IS NOT NULL
      AND away_score IS NOT NULL
      AND (? IS NULL OR week <= ?)
)
SELECT
    team,
    COUNT(*) AS games,
    SUM(points_for) AS points_for,
    SUM(points_against) AS points_against,
    SUM(points_for) - SUM(points_against) AS point_diff,
    AVG(points_for) AS ppg,
    AVG(points_against) AS papg
FROM games
GROUP BY team
ORDER BY point_diff DESC, ppg DESC
"""

OFFENSE_SQL = """
WITH plays AS (
    SELECT
        p.posteam AS team,
        p.play_type,
        p.epa,
        p.success,
        p.yards_gained,
        p.passing_yards,
        p.rushing_yards,
        p.interception,
        p.sack,
        p.touchdown
    FROM pbp p
    INNER JOIN schedules s USING (game_id)
    WHERE p.season = ?
      AND s.game_type = 'REG'
      AND p.posteam IS NOT NULL
      AND p.play_type IN ('pass', 'run')
      AND (? IS NULL OR s.week <= ?)
)
SELECT
    team,
    COUNT(*) AS snaps,
    AVG(epa) AS off_epa_per_play,
    AVG(CAST(success AS DOUBLE)) AS success_rate,
    AVG(yards_gained) AS yards_per_play,
    AVG(epa) FILTER (WHERE play_type = 'pass') AS pass_epa_per_play,
    AVG(epa) FILTER (WHERE play_type = 'run') AS rush_epa_per_play,
    SUM(COALESCE(passing_yards, 0)) AS passing_yards,
    SUM(COALESCE(rushing_yards, 0)) AS rushing_yards,
    SUM(COALESCE(touchdown, 0)) AS tds,
    SUM(COALESCE(interception, 0)) AS ints,
    SUM(COALESCE(sack, 0)) AS sacks_taken
FROM plays
GROUP BY team
ORDER BY off_epa_per_play DESC
"""

DEFENSE_SQL = """
WITH plays AS (
    SELECT
        p.defteam AS team,
        p.play_type,
        p.epa,
        p.success,
        p.yards_gained,
        p.interception,
        p.sack,
        p.fumble_lost,
        p.touchdown
    FROM pbp p
    INNER JOIN schedules s USING (game_id)
    WHERE p.season = ?
      AND s.game_type = 'REG'
      AND p.defteam IS NOT NULL
      AND p.play_type IN ('pass', 'run')
      AND (? IS NULL OR s.week <= ?)
)
SELECT
    team,
    COUNT(*) AS snaps,
    AVG(epa) AS def_epa_per_play,
    AVG(CAST(success AS DOUBLE)) AS success_rate_allowed,
    AVG(yards_gained) AS yards_per_play_allowed,
    AVG(epa) FILTER (WHERE play_type = 'pass') AS pass_epa_allowed,
    AVG(epa) FILTER (WHERE play_type = 'run') AS rush_epa_allowed,
    SUM(COALESCE(sack, 0)) AS sacks,
    SUM(COALESCE(interception, 0)) AS ints,
    SUM(COALESCE(fumble_lost, 0)) AS fumbles_recovered,
    SUM(COALESCE(touchdown, 0)) AS tds_allowed
FROM plays
GROUP BY team
ORDER BY def_epa_per_play ASC
"""


def _params(season: int, week: int | None) -> list:
    return [season, week, week]


def team_points(con: duckdb.DuckDBPyConnection, season: int, week: int | None = None) -> TableResult:
    reason = missing_reason(con, "schedules")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(POINTS_SQL, [season, week, week, season, week, week]).df()
    return TableResult(frame)


def offense_epa(con: duckdb.DuckDBPyConnection, season: int, week: int | None = None) -> TableResult:
    reason = missing_reason(con, "pbp", "schedules")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(OFFENSE_SQL, [season, week, week]).df()
    return TableResult(frame)


def defense_epa(con: duckdb.DuckDBPyConnection, season: int, week: int | None = None) -> TableResult:
    reason = missing_reason(con, "pbp", "schedules")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(DEFENSE_SQL, [season, week, week]).df()
    return TableResult(frame)


def net_unit(con: duckdb.DuckDBPyConnection, season: int, week: int | None = None) -> TableResult:
    off = offense_epa(con, season, week)
    if off.reason:
        return off
    deff = defense_epa(con, season, week)
    if deff.reason:
        return deff
    pts = team_points(con, season, week)
    if pts.reason:
        return pts
    net = off.frame.merge(deff.frame, on="team", suffixes=("_off", "_def"))
    net["net_epa"] = net["off_epa_per_play"] - net["def_epa_per_play"]
    net = net.merge(pts.frame[["team", "ppg", "papg", "point_diff"]], on="team", how="left")
    net = net.sort_values("net_epa", ascending=False)
    cols = ["team", "off_epa_per_play", "def_epa_per_play", "net_epa", "ppg", "papg", "point_diff"]
    return TableResult(net[cols].reset_index(drop=True))
```

- [ ] **Step 4: Run Explore tests**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_analytics_queries.py -v`

Expected: PASS for the Explore tests listed above

- [ ] **Step 5: Commit** (skip if no `.git`)

```bash
git add analytics/queries.py tests/test_analytics_queries.py
git commit -m "feat: add explore warehouse queries"
```

---

### Task 4: Board queries — odds, picks, grades

**Files:**
- Modify: `analytics/queries.py`
- Modify: `tests/test_analytics_queries.py` — append tests (do not delete Explore tests)

- [ ] **Step 1: Write the failing tests** (append to `tests/test_analytics_queries.py`)

Add `latest_picks`, `live_odds_board`, and `model_grades` to the existing import from `analytics.queries`.

```python
def test_live_odds_filters_book_week(mem):
    register_table(
        mem,
        "live_odds",
        pd.DataFrame(
            [
                {
                    "season": 2026,
                    "week": 1,
                    "gameday": "2026-09-10",
                    "away_team": "SF",
                    "home_team": "SEA",
                    "spread_line": -3.5,
                    "total_line": 44.5,
                    "home_moneyline": -180,
                    "away_moneyline": 154,
                    "bookmaker": "draftkings",
                },
                {
                    "season": 2026,
                    "week": 1,
                    "gameday": "2026-09-10",
                    "away_team": "SF",
                    "home_team": "SEA",
                    "spread_line": -3.0,
                    "total_line": 45.0,
                    "home_moneyline": -170,
                    "away_moneyline": 150,
                    "bookmaker": "fanduel",
                },
            ]
        ),
    )
    result = live_odds_board(mem, 2026, 1, "draftkings")
    assert len(result.frame) == 1
    assert result.frame.iloc[0]["spread_line"] == -3.5


def test_live_odds_empty_reason(mem):
    result = live_odds_board(mem, 2026, 1, "draftkings")
    assert result.reason == "no_live_odds"
    assert result.frame.empty


def test_latest_picks_one_snapshot_ensemble_first(mem):
    register_table(
        mem,
        "game_predictions",
        pd.DataFrame(
            [
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "2026-08-01T00:00:00",
                    "gameday": "2026-09-10",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "ensemble",
                    "spread_pick": "SEA",
                    "spread_confidence": 0.61,
                    "total_pick": "under",
                    "total_confidence": 0.52,
                    "proj_home_score": 24.0,
                    "proj_away_score": 20.0,
                },
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "2026-08-01T00:00:00",
                    "gameday": "2026-09-10",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "elo",
                    "spread_pick": "SF",
                    "spread_confidence": 0.51,
                    "total_pick": "over",
                    "total_confidence": 0.50,
                    "proj_home_score": 22.0,
                    "proj_away_score": 21.0,
                },
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "2026-07-01T00:00:00",
                    "gameday": "2026-09-10",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "ensemble",
                    "spread_pick": "SF",
                    "spread_confidence": 0.90,
                    "total_pick": "over",
                    "total_confidence": 0.90,
                    "proj_home_score": 1.0,
                    "proj_away_score": 1.0,
                },
            ]
        ),
    )
    result = latest_picks(mem, 2026, 1)
    assert list(result.frame["model_id"]) == ["ensemble", "elo"]
    assert result.frame.iloc[0]["spread_pick"] == "SEA"


def test_model_grades_separate_push_filters(mem):
    register_table(
        mem,
        "prediction_grades",
        pd.DataFrame(
            [
                {
                    "season": 2025,
                    "week": 1,
                    "model_id": "ensemble",
                    "spread_correct": True,
                    "spread_push": False,
                    "total_correct": False,
                    "total_push": True,
                },
                {
                    "season": 2025,
                    "week": 2,
                    "model_id": "ensemble",
                    "spread_correct": False,
                    "spread_push": True,
                    "total_correct": True,
                    "total_push": False,
                },
            ]
        ),
    )
    result = model_grades(mem, 2025)
    row = result.frame.iloc[0]
    assert row["model_id"] == "ensemble"
    assert row["ats"] == 1.0
    assert row["ou"] == 1.0
    assert int(row["n_spread"]) == 1
    assert int(row["n_total"]) == 1
```

- [ ] **Step 2: Run the new tests to verify they fail**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_analytics_queries.py::test_latest_picks_one_snapshot_ensemble_first -v`

Expected: FAIL (`latest_picks` not defined)

- [ ] **Step 3: Append to `analytics/queries.py`**

```python
ODDS_SQL = """
SELECT gameday, week, away_team, home_team, spread_line, total_line,
       home_moneyline, away_moneyline, bookmaker
FROM live_odds
WHERE season = ? AND week = ? AND bookmaker = ?
ORDER BY gameday, home_team
"""

PICKS_SQL = """
WITH latest AS (
    SELECT MAX(predicted_at) AS predicted_at
    FROM game_predictions
    WHERE season = ? AND week = ?
)
SELECT gameday, away_abbr, home_abbr, model_id, spread_pick, spread_confidence,
       total_pick, total_confidence, proj_home_score, proj_away_score
FROM game_predictions
WHERE season = ? AND week = ?
  AND predicted_at = (SELECT predicted_at FROM latest)
ORDER BY CASE WHEN model_id = 'ensemble' THEN 0 ELSE 1 END, model_id, gameday
"""

GRADES_SQL = """
SELECT
    model_id,
    AVG(CASE WHEN spread_push IS NOT TRUE THEN CAST(spread_correct AS DOUBLE) END) AS ats,
    AVG(CASE WHEN total_push IS NOT TRUE THEN CAST(total_correct AS DOUBLE) END) AS ou,
    COUNT(CASE WHEN spread_push IS NOT TRUE THEN 1 END) AS n_spread,
    COUNT(CASE WHEN total_push IS NOT TRUE THEN 1 END) AS n_total
FROM prediction_grades
WHERE season = ?
  AND (? IS NULL OR week = ?)
GROUP BY 1
ORDER BY ats DESC NULLS LAST
"""


def live_odds_board(
    con: duckdb.DuckDBPyConnection,
    season: int,
    week: int,
    bookmaker: str,
) -> TableResult:
    reason = missing_reason(con, "live_odds")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(ODDS_SQL, [season, week, bookmaker]).df()
    if frame.empty:
        return TableResult(frame, "no_live_odds")
    return TableResult(frame)


def latest_picks(con: duckdb.DuckDBPyConnection, season: int, week: int) -> TableResult:
    reason = missing_reason(con, "game_predictions")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(PICKS_SQL, [season, week, season, week]).df()
    if frame.empty:
        return TableResult(frame, "no_predictions")
    return TableResult(frame)


def model_grades(
    con: duckdb.DuckDBPyConnection,
    season: int,
    week: int | None = None,
) -> TableResult:
    reason = missing_reason(con, "prediction_grades")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(GRADES_SQL, [season, week, week]).df()
    if frame.empty:
        return TableResult(frame, "no_grades")
    return TableResult(frame)
```

Add the three names to the import in the test file.

- [ ] **Step 4: Run all query tests**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_analytics_queries.py -v`

Expected: PASS

- [ ] **Step 5: Commit** (skip if no `.git`)

```bash
git add analytics/queries.py tests/test_analytics_queries.py
git commit -m "feat: add board odds, picks, and grades queries"
```

---

### Task 5: Point `analysis.ipynb` at `analytics/`

**Files:**
- Modify: `analysis.ipynb` code cells for snapshot season, points, offense, defense, net, live board, grades

- [ ] **Step 1: After `con = setup()`, set LAST_SEASON from meta**

In the warehouse snapshot cell, keep `con = setup()` and `smoke_test(con)`, then replace the inline `MAX(season)` SQL with:

```python
from analytics.meta import stats_season

LAST_SEASON = stats_season(con) or 2025
print(f"\nLast completed season: {LAST_SEASON}")
```

- [ ] **Step 2: Replace points / offense / defense / net / board / grades cells**

Points cell:

```python
from analytics.queries import team_points

points = team_points(con, LAST_SEASON).frame
points
```

Offense cell:

```python
from analytics.queries import offense_epa

offense = offense_epa(con, LAST_SEASON).frame
offense
```

Defense cell:

```python
from analytics.queries import defense_epa

defense = defense_epa(con, LAST_SEASON).frame
defense
```

Net cell:

```python
from analytics.queries import net_unit

net = net_unit(con, LAST_SEASON).frame
net
```

Live board cell:

```python
from analytics.queries import live_odds_board
from analytics.meta import board_season_week

board_season, board_week = board_season_week(con)
live_odds_board(con, board_season or LAST_SEASON, board_week or 1, "draftkings").frame.head(20)
```

Grades cell:

```python
from analytics.queries import model_grades

grades = model_grades(con, LAST_SEASON)
grades.frame if grades.reason is None else grades.reason
```

Leave markdown cells in place. Leave the optional refresh cell as subprocess calls.

- [ ] **Step 3: Import check**

Run: `.\.venv\Scripts\python.exe -c "from analytics.queries import team_points, net_unit, live_odds_board, model_grades; from analytics.meta import stats_season; print('ok')"`

Expected: `ok`

- [ ] **Step 4: Commit** (skip if no `.git`)

```bash
git add analysis.ipynb
git commit -m "refactor: notebook uses analytics query module"
```

---

### Task 6: Plays

**Files:**
- Create: `analytics/recommendations.py`
- Create: `tests/test_analytics_recommendations.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_analytics_recommendations.py
import pandas as pd

from analytics.recommendations import build_plays, flags_for_slate, rank_units
from predictions.simulation import DEFAULT_PICK_THRESHOLD
from tests.warehouse import register_table


def test_play_includes_055_excludes_054(mem):
    register_table(
        mem,
        "game_predictions",
        pd.DataFrame(
            [
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "t1",
                    "game_id": "g1",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "ensemble",
                    "spread_pick": "SEA",
                    "spread_confidence": 0.55,
                    "total_pick": "under",
                    "total_confidence": 0.54,
                    "home_spread": -3.5,
                    "total_line": 44.5,
                },
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "t1",
                    "game_id": "g1",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "elo",
                    "spread_pick": "SEA",
                    "spread_confidence": 0.60,
                    "total_pick": "under",
                    "total_confidence": 0.51,
                    "home_spread": -3.5,
                    "total_line": 44.5,
                },
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "t1",
                    "game_id": "g1",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "poisson",
                    "spread_pick": "SF",
                    "spread_confidence": 0.56,
                    "total_pick": "over",
                    "total_confidence": 0.56,
                    "home_spread": -3.5,
                    "total_line": 44.5,
                },
            ]
        ),
    )
    result = build_plays(mem, 2026, 1, threshold=DEFAULT_PICK_THRESHOLD)
    markets = {row["market"]: row for row in result["plays"]}
    assert "spread" in markets
    assert "total" not in markets
    assert markets["spread"]["pick"] == "SEA"
    assert markets["spread"]["confidence"] == 0.55
    assert markets["spread"]["models_agree"] == 1
    assert markets["spread"]["n_base_models"] == 2
    assert markets["spread"]["game"] == "SF@SEA"
    assert markets["spread"]["line"] == -3.5


def test_plays_missing_ensemble(mem):
    register_table(
        mem,
        "game_predictions",
        pd.DataFrame(
            [
                {
                    "season": 2026,
                    "week": 1,
                    "predicted_at": "t1",
                    "game_id": "g1",
                    "away_abbr": "SF",
                    "home_abbr": "SEA",
                    "model_id": "elo",
                    "spread_pick": "SEA",
                    "spread_confidence": 0.9,
                    "total_pick": "under",
                    "total_confidence": 0.9,
                    "home_spread": -1,
                    "total_line": 40,
                }
            ]
        ),
    )
    result = build_plays(mem, 2026, 1)
    assert result["plays"] == []
    assert result["reason"] == "no_ensemble_picks"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_analytics_recommendations.py::test_play_includes_055_excludes_054 -v`

Expected: FAIL (`analytics.recommendations` missing)

- [ ] **Step 3: Implement plays**

```python
# analytics/recommendations.py
from __future__ import annotations

from typing import Any

import duckdb
import pandas as pd

from analytics.db import missing_reason
from analytics.queries import defense_epa, latest_picks, net_unit, offense_epa, team_points
from predictions.simulation import DEFAULT_PICK_THRESHOLD


def build_plays(
    con: duckdb.DuckDBPyConnection,
    season: int,
    week: int,
    threshold: float = DEFAULT_PICK_THRESHOLD,
) -> dict[str, Any]:
    reason = missing_reason(con, "game_predictions")
    if reason:
        return {"plays": [], "reason": reason}
    picks = latest_picks(con, season, week)
    frame = picks.frame
    if frame.empty:
        return {"plays": [], "reason": picks.reason or "no_predictions"}
    ens = frame[frame["model_id"] == "ensemble"]
    if ens.empty:
        return {"plays": [], "reason": "no_ensemble_picks"}
    base = frame[frame["model_id"] != "ensemble"]
    plays: list[dict[str, Any]] = []
    for row in ens.itertuples(index=False):
        n_base = int(base[base["away_abbr"].eq(row.away_abbr) & base["home_abbr"].eq(row.home_abbr)].shape[0])
        game_base = base[base["away_abbr"].eq(row.away_abbr) & base["home_abbr"].eq(row.home_abbr)]
        game = f"{row.away_abbr}@{row.home_abbr}"
        if row.spread_confidence is not None and float(row.spread_confidence) >= threshold:
            agree = int(game_base["spread_pick"].eq(row.spread_pick).sum()) if not game_base.empty else 0
            line = getattr(row, "home_spread", None)
            if line is None:
                line = _lookup_line(con, season, week, row.home_abbr, "home_spread")
            plays.append(
                {
                    "game": game,
                    "market": "spread",
                    "pick": row.spread_pick,
                    "line": line,
                    "confidence": float(row.spread_confidence),
                    "models_agree": agree,
                    "n_base_models": n_base,
                }
            )
        if row.total_confidence is not None and float(row.total_confidence) >= threshold:
            agree = int(game_base["total_pick"].eq(row.total_pick).sum()) if not game_base.empty else 0
            line = getattr(row, "total_line", None)
            if line is None:
                line = _lookup_line(con, season, week, row.home_abbr, "total_line")
            plays.append(
                {
                    "game": game,
                    "market": "total",
                    "pick": row.total_pick,
                    "line": line,
                    "confidence": float(row.total_confidence),
                    "models_agree": agree,
                    "n_base_models": n_base,
                }
            )
    return {"plays": plays, "reason": None}


def _lookup_line(con, season, week, home_abbr, column) -> float | None:
    if missing_reason(con, "game_predictions"):
        return None
    if column not in con.sql("SELECT * FROM game_predictions LIMIT 0").df().columns:
        return None
    row = con.execute(
        f"""
        SELECT {column}
        FROM game_predictions
        WHERE season = ? AND week = ? AND home_abbr = ? AND model_id = 'ensemble'
        ORDER BY predicted_at DESC
        LIMIT 1
        """,
        [season, week, home_abbr],
    ).fetchone()
    return None if not row else row[0]
```

`latest_picks` currently does **not** select `home_spread` / `total_line`. **Change `PICKS_SQL`** in `analytics/queries.py` to include `home_spread, total_line` in the SELECT list (nullable if absent from older parquet — then use `SELECT *` snapshot internally for plays).

Cleaner: add a dedicated snapshot loader used by both picks and plays:

```python
def latest_prediction_snapshot(con, season: int, week: int) -> TableResult:
    reason = missing_reason(con, "game_predictions")
    if reason:
        return TableResult(pd.DataFrame(), reason)
    frame = con.execute(
        """
        WITH latest AS (
            SELECT MAX(predicted_at) AS predicted_at
            FROM game_predictions
            WHERE season = ? AND week = ?
        )
        SELECT *
        FROM game_predictions
        WHERE season = ? AND week = ?
          AND predicted_at = (SELECT predicted_at FROM latest)
        """,
        [season, week, season, week],
    ).df()
    if frame.empty:
        return TableResult(frame, "no_predictions")
    return TableResult(frame)
```

Then `latest_picks` projects the display columns from that snapshot (missing columns become null). `build_plays` uses the full snapshot. Refactor `latest_picks` to call `latest_prediction_snapshot` so Task 4 tests still pass. If `home_spread` is missing, `line` is `None`.

**Do not use `_lookup_line` if the snapshot already has the columns.** Prefer snapshot + getattr. Delete `_lookup_line` if unused after that.

- [ ] **Step 4: Run play tests**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_analytics_recommendations.py tests/test_analytics_queries.py::test_latest_picks_one_snapshot_ensemble_first -v`

Expected: PASS

- [ ] **Step 5: Commit** (skip if no `.git`)

```bash
git add analytics/recommendations.py analytics/queries.py tests/test_analytics_recommendations.py
git commit -m "feat: add recommendation plays from ensemble snapshot"
```

---

### Task 7: Team/unit flags

**Files:**
- Modify: `analytics/recommendations.py`
- Modify: `tests/test_analytics_recommendations.py`

- [ ] **Step 1: Write the failing tests**

```python
def _ranked_ten() -> pd.DataFrame:
    teams = [f"T{i:02d}" for i in range(1, 11)]
    # T01 best offense/net/ppg, T10 worst defense (highest def EPA) and highest papg
    return pd.DataFrame(
        {
            "team": teams,
            "off_epa_per_play": [0.2 - i * 0.02 for i in range(10)],
            "def_epa_per_play": [-0.2 + i * 0.02 for i in range(10)],
            "net_epa": [0.4 - i * 0.04 for i in range(10)],
            "ppg": [30 - i for i in range(10)],
            "papg": [14 + i for i in range(10)],
        }
    )


def test_offense_vs_weak_defense_flag():
    ranked = rank_units(_ranked_ten())
    games = pd.DataFrame([{"away_team": "T01", "home_team": "T10"}])
    flags = flags_for_slate(ranked, games)
    kinds = {(f["team"], f["kind"]) for f in flags}
    assert ("T01", "offense_vs_weak_defense") in kinds
    assert any("T01" in f["text"] and "T10" in f["text"] for f in flags)


def test_midpack_no_flags():
    ranked = rank_units(_ranked_ten())
    games = pd.DataFrame([{"away_team": "T05", "home_team": "T06"}])
    flags = flags_for_slate(ranked, games)
    assert flags == []


def test_at_most_two_flags_per_team_per_game():
    ranked = rank_units(_ranked_ten())
    games = pd.DataFrame([{"away_team": "T01", "home_team": "T10"}])
    flags = flags_for_slate(ranked, games)
    for team in ("T01", "T10"):
        assert sum(1 for f in flags if f["team"] == team) <= 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_analytics_recommendations.py::test_offense_vs_weak_defense_flag -v`

Expected: FAIL (`rank_units` not defined)

- [ ] **Step 3: Implement ranking + flags**

Append to `analytics/recommendations.py`:

```python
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
    if not net.frame.empty and "schedules" in net.frame.columns:
        pass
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
    reason = plays["reason"] if plays["reason"] and not plays["plays"] else None
    if flags["reason"] and not flags["flags"] and reason is None:
        # flags can be empty with no_pbp while plays still exist
        flag_reason = flags["reason"]
    else:
        flag_reason = flags["reason"]
    return {
        "plays": plays["plays"],
        "flags": flags["flags"],
        "reason": plays["reason"] if not plays["plays"] and plays["reason"] else (
            flags["reason"] if not flags["flags"] and flags["reason"] and not plays["plays"] else None
        ),
    }
```

Simplify `build_recommendations` reason to:

```python
return {
    "plays": plays["plays"],
    "flags": flags["flags"],
    "reason": plays.get("reason"),
}
```

HTTP can expose plays/flags independently; `reason` is `plays["reason"]` when plays are empty, else `null`. Flags carry emptiness via `flags: []` (and the UI can show a flags empty state when `build_flags` reason is `no_pbp`). Change the return to:

```python
return {
    "plays": plays["plays"],
    "flags": flags["flags"],
    "reason": plays["reason"],
    "flags_reason": flags["reason"],
}
```

Use `flags_reason` in the API JSON. Spec envelope `{ plays, flags, reason }` — keep `reason` for plays-empty; put flag-missing as `flags_reason` extra field (allowed). UI reads `flags_reason`.

Remove the dead `if not net.frame.empty and "schedules" in net.frame.columns: pass` branch.

**Net-gap on 10 teams:** `|net_rank_a - net_rank_b| >= 20` never fires (max gap 9). That is correct — the T01 vs T10 test should still pass via rule 1 (and maybe 4). Mid-pack T05 vs T06 should match none of rules 1, 2, 4. T01 off_rank=1, T10 def_rank=10, n=10, bottom5 is rank>=6, so rule 1 fires. T05/T06: off 5 and 6, def 5 and 6 — T05 off is top5, T06 def rank 6 is bottom5, so T05 **would** get offense_vs_weak_defense. **That breaks `test_midpack_no_flags`.**

Fix the test: use `T04` vs `T05` (T04 off rank 4 top5, T05 def rank 5 is NOT bottom5 because n-4=6). T04 vs T05: T04 off=4 top5, T05 def=5, 5 >= 6? No. T05 off=5 top5, T04 def=4, 4>=6? No. T04 def=4 top5, T05 off=5 top5 → **defense_vs_strong_offense fires**.

Use **T05 vs T06** wait that failed. Use teams whose ranks are 5 and 6 for complementary stats:

For no flags: `T06` vs `T07` (off ranks 6 and 7, neither top5; def ranks 6 and 7, neither top5; papg ranks 6 and 7 — papg_rank 1 is lowest papg (T01), T06 papg_rank=6 which is bottom5 (`>=6`). T07 ppg_rank=7 not top5. T06 ppg_rank=6 not top5. Net gap 1. Good.

Change `test_midpack_no_flags` games to `T06` vs `T07`.

- [ ] **Step 4: Run recommendation tests**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_analytics_recommendations.py -v`

Expected: PASS

- [ ] **Step 5: Commit** (skip if no `.git`)

```bash
git add analytics/recommendations.py tests/test_analytics_recommendations.py
git commit -m "feat: add team/unit recommendation flags"
```

---

### Task 8: SQL sandbox

**Files:**
- Create: `analytics/sql_sandbox.py`
- Create: `tests/test_sql_sandbox.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_sql_sandbox.py
import pandas as pd
import pytest

from analytics.sql_sandbox import SqlSandboxError, run_sql
from tests.warehouse import register_table


def test_select_allowed(mem):
    register_table(mem, "schedules", pd.DataFrame([{"season": 2025, "team": "SEA"}]))
    result = run_sql(mem, "SELECT season, team FROM schedules")
    assert result["columns"] == ["season", "team"]
    assert result["rows"] == [{"season": 2025, "team": "SEA"}]
    assert result["truncated"] is False


def test_with_allowed(mem):
    register_table(mem, "schedules", pd.DataFrame([{"season": 2025}]))
    result = run_sql(mem, "WITH x AS (SELECT season FROM schedules) SELECT * FROM x")
    assert result["rows"][0]["season"] == 2025


def test_insert_rejected(mem):
    with pytest.raises(SqlSandboxError, match="not allowed"):
        run_sql(mem, "INSERT INTO schedules VALUES (1)")


def test_copy_rejected(mem):
    with pytest.raises(SqlSandboxError, match="not allowed"):
        run_sql(mem, "COPY schedules TO 'out.parquet'")


def test_multiple_statements_rejected(mem):
    with pytest.raises(SqlSandboxError, match="multiple"):
        run_sql(mem, "SELECT 1; SELECT 2")


def test_row_cap_truncated(mem):
    register_table(mem, "schedules", pd.DataFrame({"season": list(range(10))}))
    result = run_sql(mem, "SELECT season FROM schedules", max_rows=3)
    assert len(result["rows"]) == 3
    assert result["truncated"] is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_sql_sandbox.py -v`

Expected: FAIL (`analytics.sql_sandbox` missing)

- [ ] **Step 3: Implement sandbox**

```python
# analytics/sql_sandbox.py
from __future__ import annotations

import re
from typing import Any

import duckdb

from analytics.db import rows_payload

ALLOWED = {"select", "with", "describe", "show"}
DEFAULT_TIMEOUT_S = 15
DEFAULT_MAX_ROWS = 5000


class SqlSandboxError(ValueError):
    pass


def _first_keyword(sql: str) -> str:
    stripped = sql.strip()
    stripped = re.sub(r"/\*.*?\*/", " ", stripped, flags=re.S)
    lines = []
    for line in stripped.splitlines():
        if "--" in line:
            line = line[: line.index("--")]
        lines.append(line)
    stripped = " ".join(lines).strip()
    match = re.match(r"([A-Za-z]+)", stripped)
    if not match:
        raise SqlSandboxError("empty query")
    return match.group(1).lower()


def assert_allowed(sql: str) -> str:
    stripped = sql.strip()
    if not stripped:
        raise SqlSandboxError("empty query")
    body = stripped.rstrip(";").strip()
    if ";" in body:
        raise SqlSandboxError("multiple statements are not allowed")
    keyword = _first_keyword(body)
    if keyword not in ALLOWED:
        raise SqlSandboxError(f"{keyword.upper()} is not allowed")
    return body


def run_sql(
    con: duckdb.DuckDBPyConnection,
    query: str,
    *,
    max_rows: int = DEFAULT_MAX_ROWS,
    timeout_s: int = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    sql = assert_allowed(query)
    # DuckDB has no portable statement_timeout; tests do not need the timer.
    # Production routes may still pass timeout_s for a future interrupt wrapper.
    _ = timeout_s
    frame = con.sql(sql).df()
    truncated = len(frame) > max_rows
    if truncated:
        frame = frame.iloc[:max_rows]
    columns = list(frame.columns)
    return {"columns": columns, "rows": rows_payload(frame), "truncated": bool(truncated)}
```

- [ ] **Step 4: Run tests**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_sql_sandbox.py -v`

Expected: PASS

- [ ] **Step 5: Commit** (skip if no `.git`)

```bash
git add analytics/sql_sandbox.py tests/test_sql_sandbox.py
git commit -m "feat: add SELECT-only SQL sandbox"
```

---

### Task 9: Job runner

**Files:**
- Create: `app/__init__.py`
- Create: `app/jobs.py`
- Create: `tests/test_jobs.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_jobs.py
import time
from types import SimpleNamespace

import pytest

from analytics.db import QueryCache
from app.jobs import JobBusyError, current, start


def test_second_start_raises_busy(monkeypatch):
    def fake_popen(*args, **kwargs):
        proc = SimpleNamespace(pid=1, returncode=None)

        def wait(timeout=None):
            time.sleep(0.2)
            proc.returncode = 0
            return 0

        proc.wait = wait
        proc.poll = lambda: proc.returncode
        return proc

    monkeypatch.setattr("app.jobs.subprocess.Popen", fake_popen)
    start("rebuild")
    with pytest.raises(JobBusyError):
        start("rebuild")
    # let the first job finish
    for _ in range(20):
        if current().status != "running":
            break
        time.sleep(0.05)
    assert current().status in {"succeeded", "failed", "idle"}


def test_nonzero_exit_failed(monkeypatch):
    def fake_popen(*args, **kwargs):
        proc = SimpleNamespace(pid=1, returncode=1)
        proc.wait = lambda timeout=None: 1
        proc.poll = lambda: 1
        return proc

    monkeypatch.setattr("app.jobs.subprocess.Popen", fake_popen)
    start("rebuild")
    for _ in range(20):
        if current().status != "running":
            break
        time.sleep(0.05)
    assert current().status == "failed"


def test_success_clears_cache(monkeypatch):
    cache = QueryCache()
    cache.set(("points", 2025, None), "cached")

    def fake_popen(*args, **kwargs):
        proc = SimpleNamespace(pid=1, returncode=0)
        proc.wait = lambda timeout=None: 0
        proc.poll = lambda: 0
        return proc

    monkeypatch.setattr("app.jobs.subprocess.Popen", fake_popen)
    start("rebuild", on_success=cache.clear)
    for _ in range(20):
        if current().status != "running":
            break
        time.sleep(0.05)
    assert current().status == "succeeded"
    assert cache.get(("points", 2025, None)) is None
```

These tests share process-global job state. **Reset state in a fixture:**

```python
@pytest.fixture(autouse=True)
def _reset_jobs():
    from app import jobs
    jobs._reset_for_tests()
    yield
    jobs._reset_for_tests()
```

If a previous test left a running thread, `_reset_for_tests` must wait or the 409 test will flake. Implement `_reset_for_tests` to set status idle and drop the process handle after `wait` with timeout, or refuse to start tests until idle.

- [ ] **Step 2: Run tests to verify they fail**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_jobs.py -v`

Expected: FAIL (`app.jobs` missing)

- [ ] **Step 3: Implement jobs**

```python
# app/__init__.py
```

```python
# app/jobs.py
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from common import DATA_DIR, ROOT

JOB_DIR = DATA_DIR / "jobs"
STATUS_PATH = JOB_DIR / "current.json"
LOG_PATH = JOB_DIR / "current.log"

ACTIONS = {
    "update": ["update.py"],
    "predict": ["predict.py"],
    "grade": ["grade.py"],
    "rebuild": ["setup_duckdb.py"],
}


class JobBusyError(RuntimeError):
    pass


@dataclass
class JobState:
    status: str = "idle"
    action: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    log_tail: str = ""
    argv: list[str] | None = None


_lock = threading.Lock()
_state = JobState()
_thread: threading.Thread | None = None


def current() -> JobState:
    with _lock:
        log = LOG_PATH.read_text(encoding="utf-8", errors="replace")[-4000:] if LOG_PATH.exists() else _state.log_tail
        return JobState(
            status=_state.status,
            action=_state.action,
            started_at=_state.started_at,
            finished_at=_state.finished_at,
            log_tail=log,
            argv=list(_state.argv) if _state.argv else None,
        )


def is_rebuild_running() -> bool:
    st = current()
    return st.status == "running" and st.action == "rebuild"


def _persist(state: JobState) -> None:
    JOB_DIR.mkdir(parents=True, exist_ok=True)
    STATUS_PATH.write_text(json.dumps(asdict(state), indent=2), encoding="utf-8")


def _argv(action: str, season: int | None, week: int | None) -> list[str]:
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action}")
    cmd = [sys.executable, str(ROOT / ACTIONS[action][0])]
    if action == "predict" and week is not None:
        cmd.extend(["--week", str(week)])
    if action == "grade":
        if season is None:
            raise ValueError("grade requires season")
        cmd.extend(["--season", str(season)])
        if week is not None:
            cmd.extend(["--week", str(week)])
    return cmd


def start(
    action: str,
    *,
    season: int | None = None,
    week: int | None = None,
    on_success: Callable[[], None] | None = None,
) -> JobState:
    argv = _argv(action, season, week)
    with _lock:
        if _state.status == "running":
            raise JobBusyError("pipeline already running")
        JOB_DIR.mkdir(parents=True, exist_ok=True)
        LOG_PATH.write_text("", encoding="utf-8")
        now = datetime.now(timezone.utc).isoformat()
        _state.status = "running"
        _state.action = action
        _state.started_at = now
        _state.finished_at = None
        _state.log_tail = ""
        _state.argv = argv
        _persist(_state)

    def _run() -> None:
        global _state
        log_handle = LOG_PATH.open("w", encoding="utf-8")
        try:
            proc = subprocess.Popen(
                argv,
                cwd=str(ROOT),
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                text=True,
            )
            code = proc.wait()
        finally:
            log_handle.close()
        with _lock:
            _state.finished_at = datetime.now(timezone.utc).isoformat()
            _state.status = "succeeded" if code == 0 else "failed"
            _state.log_tail = LOG_PATH.read_text(encoding="utf-8", errors="replace")[-4000:]
            _persist(_state)
        if code == 0 and on_success is not None:
            on_success()

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    return current()


def _reset_for_tests() -> None:
    global _state, _thread
    with _lock:
        _state = JobState()
        _thread = None
```

Note: tests monkeypatch `subprocess.Popen` and do not open a real log from the process stdout. The implementation writes stdout to `LOG_PATH`. Fake Popen in tests does not use stdout; that is fine.

Race: `start` sets running then launches thread. Second `start` in the 409 test must happen before the thread finishes. The 0.2s wait in the first fake Popen covers that.

Fake Popen in tests does not write the log file; `current()` still works.

- [ ] **Step 4: Run job tests**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_jobs.py -v`

Expected: PASS. If `test_second_start_raises_busy` flakes because `_run` finishes too fast, increase the fake wait, not the production code.

- [ ] **Step 5: Commit** (skip if no `.git`)

```bash
git add app/jobs.py app/__init__.py tests/test_jobs.py
git commit -m "feat: add one-at-a-time pipeline job runner"
```

---

### Task 10: FastAPI app and routes

**Files:**
- Create: `app/main.py`
- Modify: `requirements.txt` — add `fastapi`, `uvicorn`, `pydantic`
- Create: `tests/test_app_api.py`

- [ ] **Step 1: Add dependencies and write API tests**

Append to `requirements.txt`:

```
fastapi>=0.115
uvicorn>=0.32
pydantic>=2.0
```

Then install: `.\.venv\Scripts\python.exe -m pip install fastapi uvicorn pydantic`

```python
# tests/test_app_api.py
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from analytics.db import QueryCache
from app.jobs import JobBusyError
from app.main import create_app, get_cache, get_con
from tests.warehouse import register_table


@pytest.fixture
def client(mem):
    register_table(
        mem,
        "schedules",
        pd.DataFrame(
            [
                {
                    "game_id": "2025_01_SF_SEA",
                    "season": 2025,
                    "week": 1,
                    "game_type": "REG",
                    "home_team": "SEA",
                    "away_team": "SF",
                    "home_score": 24,
                    "away_score": 17,
                }
            ]
        ),
    )
    app = create_app()
    app.dependency_overrides[get_con] = lambda: mem
    app.dependency_overrides[get_cache] = lambda: QueryCache()
    with TestClient(app) as test_client:
        yield test_client


def test_meta_ok(client):
    res = client.get("/api/meta")
    assert res.status_code == 200
    body = res.json()
    assert body["stats_season"] == 2025
    assert "views" in body
    assert "job" in body


def test_explore_points(client):
    res = client.get("/api/explore/points", params={"season": 2025})
    assert res.status_code == 200
    body = res.json()
    assert body["reason"] is None
    assert body["rows"][0]["team"] in {"SEA", "SF"}


def test_sql_rejects_insert(client):
    res = client.post("/api/sql", json={"query": "INSERT INTO schedules VALUES (1)"})
    assert res.status_code == 400
    assert "detail" in res.json()


def test_jobs_conflict(client, monkeypatch):
    def boom(**kwargs):
        raise JobBusyError("pipeline already running")

    monkeypatch.setattr("app.main.start_job", boom)
    res = client.post("/api/jobs", json={"action": "rebuild"})
    assert res.status_code == 409


def test_explore_pipeline_busy(client, monkeypatch):
    monkeypatch.setattr("app.main.is_rebuild_running", lambda: True)
    res = client.get("/api/explore/points", params={"season": 2025})
    assert res.status_code == 503
    assert res.json()["reason"] == "pipeline_busy"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_app_api.py -v`

Expected: FAIL (`app.main` missing)

- [ ] **Step 3: Implement FastAPI**

```python
# app/main.py
from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from analytics.db import QueryCache, connect_readonly, rows_payload
from analytics.meta import stats_season, warehouse_meta
from analytics.queries import (
    defense_epa,
    latest_picks,
    live_odds_board,
    model_grades,
    net_unit,
    offense_epa,
    team_points,
)
from analytics.recommendations import build_recommendations
from analytics.sql_sandbox import SqlSandboxError, run_sql
from analytics.types import TableResult
from app.jobs import JobBusyError, current, is_rebuild_running, start
from common import ROOT

CACHE = QueryCache()


def get_con() -> duckdb.DuckDBPyConnection:
    return connect_readonly()


def get_cache() -> QueryCache:
    return CACHE


def start_job(action: str, *, season: int | None = None, week: int | None = None):
    return start(action, season=season, week=week, on_success=CACHE.clear)


def _table_payload(result: TableResult) -> dict[str, Any]:
    return {"rows": rows_payload(result.frame), "reason": result.reason}


def _cached(cache: QueryCache, key: tuple, fn):
    hit = cache.get(key)
    if hit is not None:
        return hit
    value = fn()
    cache.set(key, value)
    return value


def create_app() -> FastAPI:
    app = FastAPI(title="nfl-verse analytics")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _guard_busy() -> None:
        if is_rebuild_running():
            raise HTTPException(status_code=503, detail={"reason": "pipeline_busy"})

    @app.get("/api/meta")
    def meta(con: duckdb.DuckDBPyConnection = Depends(get_con)):
        payload = warehouse_meta(con)
        payload["job"] = current().__dict__
        return payload

    @app.get("/api/explore/points")
    def explore_points(
        season: int,
        week: int | None = None,
        con: duckdb.DuckDBPyConnection = Depends(get_con),
        cache: QueryCache = Depends(get_cache),
    ):
        _guard_busy()
        result = _cached(cache, ("points", season, week), lambda: team_points(con, season, week))
        return _table_payload(result)

    @app.get("/api/explore/offense")
    def explore_offense(
        season: int,
        week: int | None = None,
        con: duckdb.DuckDBPyConnection = Depends(get_con),
        cache: QueryCache = Depends(get_cache),
    ):
        _guard_busy()
        result = _cached(cache, ("offense", season, week), lambda: offense_epa(con, season, week))
        return _table_payload(result)

    @app.get("/api/explore/defense")
    def explore_defense(
        season: int,
        week: int | None = None,
        con: duckdb.DuckDBPyConnection = Depends(get_con),
        cache: QueryCache = Depends(get_cache),
    ):
        _guard_busy()
        result = _cached(cache, ("defense", season, week), lambda: defense_epa(con, season, week))
        return _table_payload(result)

    @app.get("/api/explore/net")
    def explore_net(
        season: int,
        week: int | None = None,
        con: duckdb.DuckDBPyConnection = Depends(get_con),
        cache: QueryCache = Depends(get_cache),
    ):
        _guard_busy()
        result = _cached(cache, ("net", season, week), lambda: net_unit(con, season, week))
        return _table_payload(result)

    @app.get("/api/board/odds")
    def board_odds(
        season: int,
        week: int,
        bookmaker: str = "draftkings",
        con: duckdb.DuckDBPyConnection = Depends(get_con),
    ):
        _guard_busy()
        return _table_payload(live_odds_board(con, season, week, bookmaker))

    @app.get("/api/board/picks")
    def board_picks(
        season: int,
        week: int,
        con: duckdb.DuckDBPyConnection = Depends(get_con),
    ):
        _guard_busy()
        return _table_payload(latest_picks(con, season, week))

    @app.get("/api/board/grades")
    def board_grades(
        season: int,
        week: int | None = None,
        con: duckdb.DuckDBPyConnection = Depends(get_con),
    ):
        _guard_busy()
        return _table_payload(model_grades(con, season, week))

    @app.get("/api/recommendations")
    def recommendations(
        season: int,
        week: int,
        threshold: float | None = None,
        con: duckdb.DuckDBPyConnection = Depends(get_con),
    ):
        _guard_busy()
        stats = stats_season(con) or season
        from predictions.simulation import DEFAULT_PICK_THRESHOLD

        return build_recommendations(
            con,
            season=season,
            week=week,
            stats_season=stats,
            threshold=threshold if threshold is not None else DEFAULT_PICK_THRESHOLD,
        )

    class SqlBody(BaseModel):
        query: str

    @app.post("/api/sql")
    def sql_endpoint(body: SqlBody, con: duckdb.DuckDBPyConnection = Depends(get_con)):
        _guard_busy()
        try:
            return run_sql(con, body.query)
        except SqlSandboxError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    class JobBody(BaseModel):
        action: str
        season: int | None = None
        week: int | None = None

    @app.get("/api/jobs/current")
    def job_current():
        return current().__dict__

    @app.post("/api/jobs")
    def job_start(body: JobBody):
        try:
            state = start_job(body.action, season=body.season, week=body.week)
        except JobBusyError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return state.__dict__

    dist = ROOT / "web" / "dist"
    if dist.exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="spa")
    return app


app = create_app()
```

**503 JSON shape:** FastAPI `HTTPException(detail={"reason": "pipeline_busy"})` puts that under `detail`, not top-level `reason`. The test expects `res.json()["reason"]`. Either:

- use a custom exception handler that returns `{"reason": "pipeline_busy"}` with status 503, or
- change the test to `res.json()["detail"]["reason"]`.

**Do the exception handler** so the UI can read `reason` on 503:

```python
from fastapi.responses import JSONResponse

@app.exception_handler(HTTPException)
async def http_exc(request, exc: HTTPException):
    if exc.status_code == 503 and isinstance(exc.detail, dict):
        return JSONResponse(status_code=503, content=exc.detail)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
```

**Cached TableResult objects** stored in QueryCache are fine. `_cached` returns TableResult.

**JobState.__dict__** includes dataclass fields. Prefer `asdict(current())` from `dataclasses`.

If `create_app()` mounts StaticFiles only when dist exists, TestClient still works.

Close read-only connections: `get_con` in production should close after the request. Use a generator:

```python
def get_con():
    con = connect_readonly()
    try:
        yield con
    finally:
        con.close()
```

Tests override `get_con` with `lambda: mem` which is not a generator — FastAPI accepts a plain return. Keep the override as a lambda; production uses the generator.

- [ ] **Step 4: Run API + unit tests**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_app_api.py tests/test_jobs.py tests/test_sql_sandbox.py tests/test_analytics_queries.py tests/test_analytics_recommendations.py -v`

Expected: PASS

- [ ] **Step 5: Commit** (skip if no `.git`)

```bash
git add app/main.py requirements.txt tests/test_app_api.py
git commit -m "feat: add FastAPI analytics routes and job endpoints"
```

---

### Task 11: React scaffold + chrome

**Files:**
- Create: `web/package.json`
- Create: `web/vite.config.ts`
- Create: `web/tsconfig.json`
- Create: `web/tsconfig.app.json`
- Create: `web/index.html`
- Create: `web/src/main.tsx`
- Create: `web/src/vite-env.d.ts`
- Create: `web/src/api.ts`
- Create: `web/src/types.ts`
- Create: `web/src/App.tsx`
- Create: `web/src/App.css`
- Create: `web/src/pages/Explore.tsx` (placeholder)
- Create: `web/src/pages/Board.tsx` (placeholder)
- Create: `web/src/pages/Recommendations.tsx` (placeholder)
- Create: `web/src/pages/Sql.tsx` (placeholder)

No pytest for this task. Manual: `npm install` then `npm run build` must succeed.

- [ ] **Step 1: Write package + Vite + TS config**

`web/package.json`:

```json
{
  "name": "nfl-verse-web",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "plotly.js-dist-min": "^2.35.3",
    "react": "^18.3.1",
    "react-dom": "^18.3.1",
    "react-router-dom": "^6.28.0"
  },
  "devDependencies": {
    "@types/react": "^18.3.12",
    "@types/react-dom": "^18.3.1",
    "@vitejs/plugin-react": "^4.3.4",
    "typescript": "^5.6.3",
    "vite": "^5.4.11"
  }
}
```

`web/vite.config.ts`:

```ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
```

`web/tsconfig.json`:

```json
{
  "files": [],
  "references": [{ "path": "./tsconfig.app.json" }]
}
```

`web/tsconfig.app.json`:

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "useDefineForClassFields": true,
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,
    "moduleResolution": "bundler",
    "isolatedModules": true,
    "jsx": "react-jsx",
    "strict": true,
    "noEmit": true
  },
  "include": ["src"]
}
```

`web/index.html`:

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>nfl-verse</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

`web/src/vite-env.d.ts`:

```ts
/// <reference types="vite/client" />
declare module "plotly.js-dist-min";
```

`web/src/types.ts`:

```ts
export type TableResponse = { rows: Record<string, unknown>[]; reason: string | null };

export type JobState = {
  status: "idle" | "running" | "failed" | "succeeded";
  action: string | null;
  started_at: string | null;
  finished_at: string | null;
  log_tail: string;
};

export type Meta = {
  stats_season: number | null;
  board_season: number | null;
  board_week: number | null;
  bookmakers: string[];
  views: Record<string, number | null>;
  job: JobState;
};

export type Play = {
  game: string;
  market: "spread" | "total";
  pick: string;
  line: number | null;
  confidence: number;
  models_agree: number;
  n_base_models: number;
};

export type Flag = {
  team: string;
  opponent: string;
  kind: string;
  text: string;
};
```

`web/src/api.ts`:

```ts
import type { JobState, Meta, TableResponse } from "./types";

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = (body as { detail?: string; reason?: string }).detail
      ?? (body as { reason?: string }).reason
      ?? res.statusText;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return body as T;
}

export const api = {
  meta: () => http<Meta>("/api/meta"),
  explore: (name: "points" | "offense" | "defense" | "net", season: number, week?: number | null) => {
    const q = new URLSearchParams({ season: String(season) });
    if (week != null) q.set("week", String(week));
    return http<TableResponse>(`/api/explore/${name}?${q}`);
  },
  odds: (season: number, week: number, bookmaker: string) =>
    http<TableResponse>(`/api/board/odds?season=${season}&week=${week}&bookmaker=${encodeURIComponent(bookmaker)}`),
  picks: (season: number, week: number) =>
    http<TableResponse>(`/api/board/picks?season=${season}&week=${week}`),
  grades: (season: number, week?: number | null) => {
    const q = new URLSearchParams({ season: String(season) });
    if (week != null) q.set("week", String(week));
    return http<TableResponse>(`/api/board/grades?${q}`);
  },
  recommendations: (season: number, week: number) =>
    http<{ plays: unknown[]; flags: unknown[]; reason: string | null; flags_reason?: string | null }>(
      `/api/recommendations?season=${season}&week=${week}`,
    ),
  sql: (query: string) =>
    http<{ columns: string[]; rows: Record<string, unknown>[]; truncated: boolean }>("/api/sql", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    }),
  job: () => http<JobState>("/api/jobs/current"),
  startJob: (action: string, season?: number | null, week?: number | null) =>
    http<JobState>("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, season, week }),
    }),
};

export const REASON_HELP: Record<string, string> = {
  no_pbp: "python -m api.download_pbp",
  no_schedules: "python update.py --schedules",
  no_live_odds: "python update.py --odds",
  no_predictions: "python predict.py",
  no_grades: "python grade.py --season <season>",
  no_ensemble_picks: "python predict.py",
  pipeline_busy: "wait for the pipeline job to finish",
};
```

`web/src/App.css` — functional dark chrome:

```css
:root { font-family: "Segoe UI", system-ui, sans-serif; color: #e8e8e8; background: #111; }
body { margin: 0; }
a { color: inherit; text-decoration: none; }
header { display: flex; gap: 1rem; align-items: center; padding: 0.75rem 1rem; background: #1b1b1b; }
header nav { display: flex; gap: 0.75rem; }
header nav a.active { font-weight: 700; border-bottom: 2px solid #c9a227; }
header .filters { margin-left: auto; display: flex; gap: 0.5rem; }
.pipeline { display: flex; gap: 0.5rem; align-items: center; padding: 0.4rem 1rem; background: #222; font-size: 0.85rem; }
main { padding: 1rem; }
table { border-collapse: collapse; width: 100%; font-size: 0.9rem; }
th, td { border-bottom: 1px solid #333; padding: 0.35rem 0.5rem; text-align: left; }
.banner { background: #3a2a00; padding: 0.5rem 0.75rem; margin-bottom: 1rem; }
.empty { opacity: 0.8; }
button { background: #333; color: #eee; border: 1px solid #555; padding: 0.25rem 0.6rem; cursor: pointer; }
button:disabled { opacity: 0.5; cursor: not-allowed; }
textarea { width: 100%; min-height: 8rem; background: #1a1a1a; color: #eee; }
.chips { display: flex; gap: 0.4rem; flex-wrap: wrap; margin: 0.5rem 0; }
```

`web/src/App.tsx`:

```tsx
import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { api, REASON_HELP } from "./api";
import type { JobState, Meta } from "./types";
import Board from "./pages/Board";
import Explore from "./pages/Explore";
import Recommendations from "./pages/Recommendations";
import Sql from "./pages/Sql";

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [season, setSeason] = useState<number>(2026);
  const [week, setWeek] = useState<number>(1);
  const [bookmaker, setBookmaker] = useState("draftkings");
  const [exploreSeason, setExploreSeason] = useState<number>(2025);
  const [exploreWeek, setExploreWeek] = useState<number | "">("");
  const [job, setJob] = useState<JobState | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.meta().then((m) => {
      setMeta(m);
      if (m.board_season) setSeason(m.board_season);
      if (m.board_week) setWeek(m.board_week);
      if (m.stats_season) setExploreSeason(m.stats_season);
      if (m.bookmakers.includes("draftkings")) setBookmaker("draftkings");
      else if (m.bookmakers[0]) setBookmaker(m.bookmakers[0]);
      setJob(m.job);
    }).catch((err) => setError(String(err)));
  }, []);

  useEffect(() => {
    if (job?.status !== "running") return;
    const id = setInterval(() => {
      api.job().then(setJob).catch(() => undefined);
    }, 1500);
    return () => clearInterval(id);
  }, [job?.status]);

  function run(action: string) {
    setError(null);
    api.startJob(action, season, week).then(setJob).catch((err) => setError(String(err)));
  }

  const busy = job?.status === "running";

  return (
    <>
      <header>
        <strong>nfl-verse</strong>
        <nav>
          <NavLink to="/" end>Explore</NavLink>
          <NavLink to="/board">Board</NavLink>
          <NavLink to="/recommendations">Recommendations</NavLink>
          <NavLink to="/sql">SQL</NavLink>
        </nav>
        <div className="filters">
          <label>Season <input type="number" value={season} onChange={(e) => setSeason(Number(e.target.value))} /></label>
          <label>Week <input type="number" value={week} onChange={(e) => setWeek(Number(e.target.value))} /></label>
          <label>
            Book
            <select value={bookmaker} onChange={(e) => setBookmaker(e.target.value)}>
              {(meta?.bookmakers.length ? meta.bookmakers : ["draftkings"]).map((b) => (
                <option key={b}>{b}</option>
              ))}
            </select>
          </label>
        </div>
      </header>
      <div className="pipeline">
        <button disabled={busy} onClick={() => run("update")}>Update</button>
        <button disabled={busy} onClick={() => run("predict")}>Predict</button>
        <button disabled={busy} onClick={() => run("grade")}>Grade</button>
        <button disabled={busy} onClick={() => run("rebuild")}>Rebuild views</button>
        <span>{job ? `${job.status}${job.action ? ` · ${job.action}` : ""}` : "idle"}</span>
      </div>
      {error && <div className="banner">{error}</div>}
      <main>
        <Routes>
          <Route
            path="/"
            element={
              <Explore
                season={exploreSeason}
                setSeason={setExploreSeason}
                week={exploreWeek}
                setWeek={setExploreWeek}
              />
            }
          />
          <Route path="/board" element={<Board season={season} week={week} bookmaker={bookmaker} />} />
          <Route path="/recommendations" element={<Recommendations season={season} week={week} />} />
          <Route path="/sql" element={<Sql exploreSeason={exploreSeason} season={season} week={week} bookmaker={bookmaker} />} />
        </Routes>
      </main>
    </>
  );
}

export function Empty({ reason }: { reason: string | null }) {
  if (!reason) return null;
  return (
    <p className="empty">
      {reason}. {REASON_HELP[reason] ?? ""}
    </p>
  );
}
```

`web/src/main.tsx`:

```tsx
import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "./App.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>,
);
```

Placeholder pages (filled in the next tasks) must compile:

```tsx
// web/src/pages/Explore.tsx
export default function Explore(props: {
  season: number;
  setSeason: (n: number) => void;
  week: number | "";
  setWeek: (v: number | "") => void;
}) {
  return <p>Explore {props.season}</p>;
}
```

```tsx
// web/src/pages/Board.tsx
export default function Board(_props: { season: number; week: number; bookmaker: string }) {
  return <p>Board</p>;
}
```

```tsx
// web/src/pages/Recommendations.tsx
export default function Recommendations(_props: { season: number; week: number }) {
  return <p>Recommendations</p>;
}
```

```tsx
// web/src/pages/Sql.tsx
export default function Sql(_props: {
  exploreSeason: number;
  season: number;
  week: number;
  bookmaker: string;
}) {
  return <p>SQL</p>;
}
```

- [ ] **Step 2: Install and build**

```powershell
cd web
npm install
npm run build
```

Expected: Vite build succeeds (exit 0). If `tsc -b` fails on project references, change the build script to `"build": "tsc -p tsconfig.app.json --noEmit && vite build"` or `"build": "vite build"`.

- [ ] **Step 3: Commit** (skip if no `.git`)

```bash
git add web
git commit -m "feat: add React analytics shell and pipeline chrome"
```

---

### Task 12: Explore and Board pages

**Files:**
- Modify: `web/src/pages/Explore.tsx`
- Modify: `web/src/pages/Board.tsx`
- Create: `web/src/SortTable.tsx`
- Create: `web/src/BarChart.tsx`

- [ ] **Step 1: Shared table + chart**

```tsx
// web/src/SortTable.tsx
import { useMemo, useState } from "react";

export default function SortTable({ rows }: { rows: Record<string, unknown>[] }) {
  const columns = rows[0] ? Object.keys(rows[0]) : [];
  const [sort, setSort] = useState<{ col: string; dir: number } | null>(null);
  const ordered = useMemo(() => {
    if (!sort) return rows;
    return [...rows].sort((a, b) => {
      const av = a[sort.col];
      const bv = b[sort.col];
      if (av == null) return 1;
      if (bv == null) return -1;
      if (av < bv) return -1 * sort.dir;
      if (av > bv) return 1 * sort.dir;
      return 0;
    });
  }, [rows, sort]);
  if (!columns.length) return null;
  return (
    <table>
      <thead>
        <tr>
          {columns.map((c) => (
            <th
              key={c}
              onClick={() =>
                setSort((s) => (s?.col === c ? { col: c, dir: s.dir * -1 } : { col: c, dir: 1 }))
              }
            >
              {c}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {ordered.map((row, i) => (
          <tr key={i}>
            {columns.map((c) => (
              <td key={c}>{row[c] == null ? "" : String(row[c])}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
```

```tsx
// web/src/BarChart.tsx
import { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

export default function BarChart({
  rows,
  x,
  y,
}: {
  rows: Record<string, unknown>[];
  x: string;
  y: string;
}) {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!el.current || !rows.length) return;
    const labels = rows.map((r) => String(r[y]));
    const values = rows.map((r) => Number(r[x]));
    Plotly.newPlot(
      el.current,
      [{ type: "bar", orientation: "h", x: values, y: labels }],
      { margin: { l: 60, r: 20, t: 10, b: 40 }, paper_bgcolor: "#111", plot_bgcolor: "#111", font: { color: "#ddd" }, height: 520 },
      { displayModeBar: false },
    );
  }, [rows, x, y]);
  return <div ref={el} />;
}
```

`web/src/pages/Explore.tsx`:

```tsx
import { useEffect, useState } from "react";
import { api } from "../api";
import { Empty } from "../App";
import BarChart from "../BarChart";
import SortTable from "../SortTable";
import type { TableResponse } from "../types";

const TABS = [
  { id: "points", label: "Points", x: "point_diff" },
  { id: "offense", label: "Offense EPA", x: "off_epa_per_play" },
  { id: "defense", label: "Defense EPA", x: "def_epa_per_play" },
  { id: "net", label: "Net unit", x: "net_epa" },
] as const;

export default function Explore(props: {
  season: number;
  setSeason: (n: number) => void;
  week: number | "";
  setWeek: (v: number | "") => void;
}) {
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("points");
  const [data, setData] = useState<TableResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const weekNum = props.week === "" ? null : props.week;

  useEffect(() => {
    setErr(null);
    api.explore(tab, props.season, weekNum).then(setData).catch((e) => setErr(String(e)));
  }, [tab, props.season, weekNum]);

  const spec = TABS.find((t) => t.id === tab)!;
  return (
    <section>
      <h2>Explore</h2>
      <p>
        <label>Stats season <input type="number" value={props.season} onChange={(e) => props.setSeason(Number(e.target.value))} /></label>
        {" "}
        <label>
          Through week
          <input
            type="number"
            value={props.week}
            onChange={(e) => props.setWeek(e.target.value === "" ? "" : Number(e.target.value))}
          />
        </label>
      </p>
      <p>
        {TABS.map((t) => (
          <button key={t.id} onClick={() => setTab(t.id)}>{t.label}</button>
        ))}
      </p>
      {err && <div className="banner">{err}</div>}
      <Empty reason={data?.reason ?? null} />
      {data?.rows?.length ? (
        <>
          <BarChart rows={data.rows} x={spec.x} y="team" />
          <SortTable rows={data.rows} />
        </>
      ) : null}
    </section>
  );
}
```

`web/src/pages/Board.tsx`:

```tsx
import { useEffect, useState } from "react";
import { api } from "../api";
import { Empty } from "../App";
import SortTable from "../SortTable";
import type { TableResponse } from "../types";

export default function Board(props: { season: number; week: number; bookmaker: string }) {
  const [odds, setOdds] = useState<TableResponse | null>(null);
  const [picks, setPicks] = useState<TableResponse | null>(null);
  const [grades, setGrades] = useState<TableResponse | null>(null);
  useEffect(() => {
    api.odds(props.season, props.week, props.bookmaker).then(setOdds).catch(() => setOdds({ rows: [], reason: "no_live_odds" }));
    api.picks(props.season, props.week).then(setPicks).catch(() => setPicks({ rows: [], reason: "no_predictions" }));
    api.grades(props.season).then(setGrades).catch(() => setGrades({ rows: [], reason: "no_grades" }));
  }, [props.season, props.week, props.bookmaker]);
  return (
    <section>
      <h2>Board · {props.season} w{props.week} · {props.bookmaker}</h2>
      <h3>Lines</h3>
      <Empty reason={odds?.reason ?? null} />
      {odds?.rows?.length ? <SortTable rows={odds.rows} /> : null}
      <h3>Picks</h3>
      <Empty reason={picks?.reason ?? null} />
      {picks?.rows?.length ? <SortTable rows={picks.rows} /> : null}
      <h3>Grades</h3>
      <Empty reason={grades?.reason ?? null} />
      {grades?.rows?.length ? <SortTable rows={grades.rows} /> : null}
    </section>
  );
}
```

- [ ] **Step 2: Build**

```powershell
cd web
npm run build
```

Expected: exit 0

- [ ] **Step 3: Commit** (skip if no `.git`)

```bash
git add web/src
git commit -m "feat: add Explore and Board pages"
```

---

### Task 13: Recommendations and SQL pages

**Files:**
- Modify: `web/src/pages/Recommendations.tsx`
- Modify: `web/src/pages/Sql.tsx`

- [ ] **Step 1: Implement pages**

```tsx
// web/src/pages/Recommendations.tsx
import { useEffect, useState } from "react";
import { api } from "../api";
import { Empty } from "../App";
import SortTable from "../SortTable";
import type { Flag, Play } from "../types";

export default function Recommendations(props: { season: number; week: number }) {
  const [plays, setPlays] = useState<Play[]>([]);
  const [flags, setFlags] = useState<Flag[]>([]);
  const [reason, setReason] = useState<string | null>(null);
  const [flagsReason, setFlagsReason] = useState<string | null>(null);
  useEffect(() => {
    api.recommendations(props.season, props.week).then((body) => {
      setPlays(body.plays as Play[]);
      setFlags(body.flags as Flag[]);
      setReason(body.reason);
      setFlagsReason(body.flags_reason ?? null);
    });
  }, [props.season, props.week]);
  return (
    <section>
      <h2>Recommendations · {props.season} w{props.week}</h2>
      <h3>Plays</h3>
      <Empty reason={plays.length ? null : reason} />
      {plays.length ? <SortTable rows={plays as unknown as Record<string, unknown>[]} /> : null}
      <h3>Team/unit flags</h3>
      <Empty reason={flags.length ? null : flagsReason} />
      {flags.length ? <ul>{flags.map((f, i) => <li key={i}>{f.text}</li>)}</ul> : null}
    </section>
  );
}
```

```tsx
// web/src/pages/Sql.tsx
import { useState } from "react";
import { api } from "../api";
import SortTable from "../SortTable";

const CHIPS: { label: string; sql: (p: { exploreSeason: number; season: number; week: number; bookmaker: string }) => string }[] = [
  {
    label: "points",
    sql: (p) =>
      `SELECT team, games, points_for, points_against, point_diff, ppg, papg
FROM (SELECT 1) -- filled by server saved query conceptually; paste explore grain:
SELECT home_team AS team FROM schedules WHERE season = ${p.exploreSeason} LIMIT 1`,
  },
];

export default function Sql(props: {
  exploreSeason: number;
  season: number;
  week: number;
  bookmaker: string;
}) {
  const [query, setQuery] = useState("SELECT * FROM live_odds LIMIT 20");
  const [rows, setRows] = useState<Record<string, unknown>[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [truncated, setTruncated] = useState(false);

  function run(sql: string) {
    setErr(null);
    api.sql(sql).then((r) => {
      setRows(r.rows);
      setTruncated(r.truncated);
    }).catch((e) => setErr(String(e)));
  }

  return (
    <section>
      <h2>SQL</h2>
      <div className="chips">
        <button onClick={() => setQuery(`SELECT team, COUNT(*) AS games FROM schedules WHERE season = ${props.exploreSeason} AND game_type = 'REG' GROUP BY 1 LIMIT 50`)}>schedules by team</button>
        <button onClick={() => setQuery(`SELECT gameday, away_team, home_team, spread_line, total_line FROM live_odds WHERE season = ${props.season} AND week = ${props.week} AND bookmaker = '${props.bookmaker}' ORDER BY gameday`)}>live odds</button>
        <button onClick={() => setQuery(`SELECT model_id, spread_pick, spread_confidence, total_pick, total_confidence FROM game_predictions WHERE season = ${props.season} AND week = ${props.week} QUALIFY predicted_at = MAX(predicted_at) OVER () ORDER BY model_id`)}>picks snapshot</button>
        <button onClick={() => setQuery("SHOW TABLES")}>SHOW TABLES</button>
      </div>
      <textarea value={query} onChange={(e) => setQuery(e.target.value)} />
      <p><button onClick={() => run(query)}>Run</button></p>
      {err && <div className="banner">{err}</div>}
      {truncated && <p className="empty">Truncated at 5,000 rows.</p>}
      <SortTable rows={rows} />
    </section>
  );
}
```

**Remove the unused `CHIPS` constant** (the dead first draft). Keep only the four buttons.

Spec: chips fill editor with **exact SQL from `analytics/queries.py`**. That SQL uses `?` placeholders. Bind values by substituting the integers/strings in the chip SQL as the buttons above do. Do **not** try to send `?` to the sandbox.

Optional later: GET `/api/sql/chips` — **out of scope**. Hard-coded chips with bound literals are enough.

- [ ] **Step 2: Build**

```powershell
cd web
npm run build
```

Expected: exit 0

- [ ] **Step 3: Manual UI pass** (required by spec)

Terminal 1: `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`

Terminal 2: `cd web; npm run dev`

Open `http://127.0.0.1:5173` and check:

1. Explore: 2025 points / offense / defense / net tables + charts
2. Board: DK lines, picks, grades empty-state if no grades
3. Recommendations: plays and flags (or empty reasons)
4. SQL: `SHOW TABLES` and a rejected `INSERT`
5. Rebuild views: button runs, log/status updates, buttons disable while running

- [ ] **Step 4: Commit** (skip if no `.git`)

```bash
git add web/src/pages
git commit -m "feat: add Recommendations and SQL pages"
```

---

### Task 14: README

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Add an Analytics UI section after “Analysis notebook (VS Code)”**

Insert:

```markdown
## Analytics UI

Local FastAPI + React on the same DuckDB warehouse. Shared SQL lives in `analytics/` (the notebook imports it too).

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
cd web
npm install
npm run dev
```

Open http://127.0.0.1:5173

| Page | What it is |
| --- | --- |
| Explore | Stats-season points / EPA / net (charts + tables). Own season control. |
| Board | Header season/week/bookmaker: live lines, latest picks, ATS/O-U grades |
| Recommendations | Plays (ensemble confidence ≥ 0.55) and team/unit flags vs this week’s opponent |
| SQL | SELECT / WITH / DESCRIBE / SHOW only |

Pipeline bar: Update (`update.py`), Predict (`predict.py`), Grade (`grade.py --season`), Rebuild views (`setup_duckdb.py`). One job at a time. Play-by-play download stays CLI: `python -m api.download_pbp`.

Bind is localhost only. No auth.
```

Also add a row to the Commands table:

`python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` | Analytics API (pair with `cd web; npm run dev`)

- [ ] **Step 2: Commit** (skip if no `.git`)

```bash
git add README.md
git commit -m "docs: how to run the analytics UI"
```

---

## Self-review (plan vs spec)

| Spec item | Task |
|---|---|
| Explore points/EPA/net + through-week | 3, 12 |
| Board odds/picks/grades (separate push filters, one snapshot) | 4, 12 |
| Plays + flags | 6, 7, 13 |
| SQL allow/deny, 5k cap | 8, 13 |
| Jobs one-at-a-time, 409, rebuild 503 | 9, 10 |
| Cache EPA, clear on success | 1, 9, 10 |
| Notebook shares `analytics/` | 5 |
| React four pages + chrome + Plotly | 11–13 |
| README | 14 |
| No PBP button, no walk-forward, no auth | non-goals, not tasked |
| `analysis.ipynb` grades empty reason | Task 5 uses `grades.reason` |

Scoring flags use bottom-5 PAPG (`rank >= n-4`), matching the spec fix (leaky defense), not “papg rank ≤ 5”.
