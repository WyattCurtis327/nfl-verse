# Game Roster Form Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the current Superset dashboards with one game-preview dashboard that shows each season-rostered player's previous 12 appearances, with an `INA` inactive flag and filter.

**Architecture:** Build `fact_game_roster_form` from Silver UDM games, season rosters, and player-game spokes. Gold cannot read Gold, so the appearance grain is rebuilt from the same spokes `fact_player_game` uses. Wrap the fact in `sem_game_roster_form`. Seed one Superset dashboard from that semantic view and remove the old dashboards.

**Tech Stack:** dbt Fusion, DuckDB, pytest, Apache Superset seed in `superset/seed_dashboards.py`.

## Global Constraints

- Charts read `semantic.sem_*` only. Do not point Superset at Gold, Silver, or parquet.
- Do not compute the last-12 window in chart SQL.
- Kickoff roster is `data/landing/rosters/roster_{season}.parquet`. Every game in a season uses that same team roster.
- Appearance window is each player's own previous 12 appearances with `metric_date` strictly before kickoff.
- Inactive means season-roster `status = 'INA'` only.
- Rates are SUM/SUM dataset metrics, matching MetricFlow names.
- Dashboard slug is `game-roster-form`. Title is `Game roster form`.
- Run tests with `.\.venv\Scripts\python.exe -m pytest`.
- Lineage: Gold reads `slv_*` models or seeds only. Semantic reads Gold only.

## File Structure

- Create: `models/gold/fact_game_roster_form.sql` — game × roster team × player form rows
- Create: `models/semantic/sem_game_roster_form.sql` — Superset wrapper
- Create: `tests/test_game_roster_form.py` — roster grain, prior-12 window, rates, inactive flag
- Modify: `models/gold/_gold.yml` — model docs and MetricFlow metrics
- Modify: `models/semantic/_semantic.yml` — semantic model entry
- Modify: `analytics/semantic_metrics.py` — `sem_game_roster_form` dataset metrics
- Modify: `superset/seed_dashboards.py` — one dashboard, drop the old ones
- Modify: `superset/_check_charts.py` — check the new slug
- Modify: `tests/test_seed_dashboards.py` — dataset and dashboard assertions
- Modify: `README.md`, `.cursor/skills/html-duckdb-dashboard/SKILL.md`, `.cursor/skills/html-duckdb-dashboard/reference.md`

---

### Task 1: Gold fact for season roster form

**Files:**
- Create: `models/gold/fact_game_roster_form.sql`
- Create: `tests/test_game_roster_form.py`
- Modify: `models/gold/_gold.yml`

**Interfaces:**
- Consumes: `slv_conf_game_hb`, `slv_nflverse_player_season_sp`, `slv_conf_team_xref_hb`, `slv_conf_player_game_offense_sp`, `slv_conf_player_game_defense_sp`
- Produces: Gold view `fact_game_roster_form` with columns `game_id`, `season`, `week`, `game_type`, `metric_date`, `home_team`, `away_team`, `player_id`, `player`, `position`, `roster_team`, `roster_team_key`, `roster_status`, `is_inactive`, `prior_games`, counting stats, metadata

- [ ] **Step 1: Write the failing test**

Create `tests/test_game_roster_form.py`:

```python
from __future__ import annotations

import pandas as pd

from tests.warehouse import build_from_frames


def _schedules() -> pd.DataFrame:
    rows = []
    for week, game_id, day, home, away in (
        (1, "2025_01_SF_SEA", "2025-09-07", "SEA", "SF"),
        (2, "2025_02_SEA_SF", "2025-09-14", "SF", "SEA"),
        (3, "2025_03_SF_SEA", "2025-09-21", "SEA", "SF"),
    ):
        rows.append(
            {
                "game_id": game_id,
                "season": 2025,
                "week": week,
                "game_type": "REG",
                "home_team": home,
                "away_team": away,
                "home_score": 24,
                "away_score": 17,
                "gameday": day,
            }
        )
    return pd.DataFrame(rows)


def _play(game_id: str, week: int, player_id: str, yards: int) -> dict:
    return {
        "season": 2025,
        "week": week,
        "game_id": game_id,
        "posteam": "SEA",
        "defteam": "SF",
        "play_type": "pass",
        "epa": 0.5,
        "qb_epa": 0.5,
        "success": 1,
        "yards_gained": yards,
        "passing_yards": yards,
        "rushing_yards": 0,
        "receiving_yards": 0,
        "complete_pass": 1,
        "pass_touchdown": 0,
        "rush_touchdown": 0,
        "touchdown": 0,
        "interception": 0,
        "sack": 0,
        "fumble_lost": 0,
        "passer_player_id": player_id,
        "passer_player_name": "P.QB",
        "rusher_player_id": None,
        "rusher_player_name": None,
        "receiver_player_id": None,
        "receiver_player_name": None,
        "fumbled_1_player_id": None,
        "fumbled_1_player_name": None,
        "fumbled_1_team": None,
        "td_player_id": None,
        "solo_tackle_1_player_id": None,
        "solo_tackle_1_player_name": None,
        "solo_tackle_2_player_id": None,
        "solo_tackle_2_player_name": None,
        "tackle_with_assist_1_player_id": None,
        "tackle_with_assist_1_player_name": None,
        "tackle_with_assist_2_player_id": None,
        "tackle_with_assist_2_player_name": None,
        "assist_tackle_1_player_id": None,
        "assist_tackle_1_player_name": None,
        "assist_tackle_2_player_id": None,
        "assist_tackle_2_player_name": None,
    }


def _pbp() -> pd.DataFrame:
    return pd.DataFrame(
        [
            _play("2025_01_SF_SEA", 1, "00-QB", 10),
            _play("2025_02_SEA_SF", 2, "00-QB", 20),
            _play("2025_03_SF_SEA", 3, "00-QB", 40),
        ]
    )


def _rosters() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "gsis_id": "00-QB",
                "season": 2025,
                "week": 1,
                "team": "SEA",
                "full_name": "Patrick Test",
                "position": "QB",
                "status": "ACT",
            },
            {
                "gsis_id": "00-INA",
                "season": 2025,
                "week": 1,
                "team": "SEA",
                "full_name": "Inactive Test",
                "position": "WR",
                "status": "INA",
            },
            {
                "gsis_id": "00-RES",
                "season": 2025,
                "week": 1,
                "team": "SF",
                "full_name": "Reserve Test",
                "position": "LB",
                "status": "RES",
            },
        ]
    )


def test_week_3_uses_season_roster_and_two_prior_appearances(tmp_path):
    con = build_from_frames(
        tmp_path,
        pbp=_pbp(),
        schedules=_schedules(),
        rosters=_rosters(),
    )
    try:
        rows = con.execute(
            """
            SELECT player_id, roster_team_key, prior_games, passing_yards, is_inactive, roster_status
            FROM fact_game_roster_form
            WHERE game_id = '2025_03_SF_SEA'
            ORDER BY player_id
            """
        ).fetchall()
        by_player = {row[0]: row for row in rows}
        assert set(by_player) == {"00-QB", "00-INA", "00-RES"}
        assert by_player["00-QB"][1] == "SEA"
        assert by_player["00-QB"][2] == 2
        assert by_player["00-QB"][3] == 30
        assert by_player["00-INA"][4] is True
        assert by_player["00-INA"][2] == 0
        assert by_player["00-RES"][4] is False
        assert by_player["00-RES"][5] == "RES"
        week1 = con.execute(
            """
            SELECT prior_games, passing_yards
            FROM fact_game_roster_form
            WHERE game_id = '2025_01_SF_SEA' AND player_id = '00-QB'
            """
        ).fetchone()
        assert week1[0] == 0
        assert week1[1] is None
    finally:
        con.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_game_roster_form.py::test_week_3_uses_season_roster_and_two_prior_appearances -v`

Expected: FAIL because `fact_game_roster_form` does not exist.

- [ ] **Step 3: Write the Gold model**

Create `models/gold/fact_game_roster_form.sql`:

```sql
{{ config(enabled=var('has_pbp', false) and var('has_schedules', false) and var('has_rosters', false)) }}

with games as (
    select
        game_id,
        season,
        week,
        game_type,
        metric_date,
        home_team_key as home_team,
        away_team_key as away_team,
        home_team_key,
        away_team_key,
        {{ sudm_meta_passthrough() }}
    from {{ ref('slv_conf_game_hb') }}
),
rosters as (
    select
        s.season,
        s.gsis_id as player_id,
        s.full_name as player,
        s.position,
        s.team as roster_team,
        coalesce(x.team_key, s.team) as roster_team_key,
        s.status as roster_status,
        s.status = 'INA' as is_inactive,
        s.meta_source_system_code,
        s.meta_source_table,
        s.meta_load_ts
    from {{ ref('slv_nflverse_player_season_sp') }} as s
    left join {{ ref('slv_conf_team_xref_hb') }} as x
        on s.team = x.source_team
    where s.gsis_id is not null
    qualify row_number() over (
        partition by s.season, coalesce(x.team_key, s.team), s.gsis_id
        order by s.meta_load_ts desc
    ) = 1
),
appearances as (
    select
        coalesce(o.game_id, d.game_id) as game_id,
        coalesce(o.player_id, d.player_id) as player_id,
        coalesce(o.metric_date, d.metric_date) as metric_date,
        o.dropbacks,
        o.attempts,
        o.completions,
        o.passing_yards,
        o.passing_tds,
        o.passing_interceptions,
        o.sacks_suffered,
        o.passing_epa,
        o.carries,
        o.rushing_yards,
        o.rushing_tds,
        o.rushing_epa,
        o.targets,
        o.receptions,
        o.receiving_yards,
        o.receiving_tds,
        o.receiving_epa,
        o.fumbles_lost,
        d.tackles,
        d.assisted_tackles,
        d.tackles_for_loss,
        d.sacks as player_sacks,
        d.qb_hits,
        d.interceptions as player_interceptions,
        d.passes_defended,
        d.fumbles_forced,
        d.fumbles_recovered as player_fumbles_recovered,
        {{ sudm_greatest_load_ts(['o.meta_load_ts', 'd.meta_load_ts']) }} as meta_load_ts
    from {{ ref('slv_conf_player_game_offense_sp') }} as o
    full outer join {{ ref('slv_conf_player_game_defense_sp') }} as d
        on o.game_id = d.game_id
       and o.team = d.team
       and o.player_id = d.player_id
),
roster_games as (
    select
        g.game_id,
        g.season,
        g.week,
        g.game_type,
        g.metric_date,
        g.home_team,
        g.away_team,
        r.player_id,
        r.player,
        r.position,
        r.roster_team,
        r.roster_team_key,
        r.roster_status,
        r.is_inactive,
        g.meta_source_system_code,
        g.meta_source_table,
        {{ sudm_greatest_load_ts(['g.meta_load_ts', 'r.meta_load_ts']) }} as meta_load_ts
    from games as g
    inner join rosters as r
        on r.season = g.season
       and r.roster_team_key in (g.home_team_key, g.away_team_key)
),
ranked as (
    select
        rg.game_id,
        rg.roster_team_key,
        rg.player_id,
        a.dropbacks,
        a.attempts,
        a.completions,
        a.passing_yards,
        a.passing_tds,
        a.passing_interceptions,
        a.sacks_suffered,
        a.passing_epa,
        a.carries,
        a.rushing_yards,
        a.rushing_tds,
        a.rushing_epa,
        a.targets,
        a.receptions,
        a.receiving_yards,
        a.receiving_tds,
        a.receiving_epa,
        a.fumbles_lost,
        a.tackles,
        a.assisted_tackles,
        a.tackles_for_loss,
        a.player_sacks,
        a.qb_hits,
        a.player_interceptions,
        a.passes_defended,
        a.fumbles_forced,
        a.player_fumbles_recovered,
        a.meta_load_ts,
        row_number() over (
            partition by rg.game_id, rg.roster_team_key, rg.player_id
            order by a.metric_date desc, a.game_id desc
        ) as appearance_rank
    from roster_games as rg
    inner join appearances as a
        on a.player_id = rg.player_id
       and a.metric_date < rg.metric_date
)
select
    rg.game_id,
    rg.season,
    rg.week,
    rg.game_type,
    rg.metric_date,
    rg.home_team,
    rg.away_team,
    rg.player_id,
    rg.player,
    rg.position,
    rg.roster_team,
    rg.roster_team_key,
    rg.roster_status,
    rg.is_inactive,
    count(r.player_id) as prior_games,
    sum(r.dropbacks) as dropbacks,
    sum(r.attempts) as attempts,
    sum(r.completions) as completions,
    sum(r.passing_yards) as passing_yards,
    sum(r.passing_tds) as passing_tds,
    sum(r.passing_interceptions) as passing_interceptions,
    sum(r.sacks_suffered) as sacks_suffered,
    sum(r.passing_epa) as passing_epa,
    sum(r.carries) as carries,
    sum(r.rushing_yards) as rushing_yards,
    sum(r.rushing_tds) as rushing_tds,
    sum(r.rushing_epa) as rushing_epa,
    sum(r.targets) as targets,
    sum(r.receptions) as receptions,
    sum(r.receiving_yards) as receiving_yards,
    sum(r.receiving_tds) as receiving_tds,
    sum(r.receiving_epa) as receiving_epa,
    sum(r.fumbles_lost) as fumbles_lost,
    sum(r.tackles) as tackles,
    sum(r.assisted_tackles) as assisted_tackles,
    sum(r.tackles_for_loss) as tackles_for_loss,
    sum(r.player_sacks) as player_sacks,
    sum(r.qb_hits) as qb_hits,
    sum(r.player_interceptions) as player_interceptions,
    sum(r.passes_defended) as passes_defended,
    sum(r.fumbles_forced) as fumbles_forced,
    sum(r.player_fumbles_recovered) as player_fumbles_recovered,
    rg.meta_source_system_code,
    'fact_game_roster_form' as meta_source_table,
    {{ sudm_greatest_load_ts(['rg.meta_load_ts', 'max(r.meta_load_ts)']) }} as meta_load_ts
from roster_games as rg
left join ranked as r
    on r.game_id = rg.game_id
   and r.roster_team_key = rg.roster_team_key
   and r.player_id = rg.player_id
   and r.appearance_rank <= 12
group by
    rg.game_id,
    rg.season,
    rg.week,
    rg.game_type,
    rg.metric_date,
    rg.home_team,
    rg.away_team,
    rg.player_id,
    rg.player,
    rg.position,
    rg.roster_team,
    rg.roster_team_key,
    rg.roster_status,
    rg.is_inactive,
    rg.meta_source_system_code,
    rg.meta_source_table,
    rg.meta_load_ts
```

Append this model to `models/gold/_gold.yml`:

```yaml
  - name: fact_game_roster_form
    description: >
      One row per game, season-roster team, and player. Counting stats are the
      player's previous 12 appearances before kickoff. is_inactive is true only
      when roster status is INA.
    semantic_model:
      enabled: "{{ var('has_pbp', false) and var('has_schedules', false) and var('has_rosters', false) }}"
    agg_time_dimension: metric_date
    columns:
      - name: game_id
        entity: {type: foreign, name: game}
      - name: player_id
        entity: {type: foreign, name: gsis_player}
      - name: metric_date
        granularity: day
        dimension: {type: time}
      - name: season
        dimension: {type: categorical}
      - name: week
        dimension: {type: categorical}
      - name: roster_team_key
        dimension: {type: categorical}
      - name: position
        dimension: {type: categorical}
      - name: is_inactive
        dimension: {type: categorical}
      - name: prior_games
      - name: meta_source_system_code
      - name: meta_source_table
      - name: meta_load_ts
        tests:
          - not_null
    metrics:
      - name: roster_form_games
        type: simple
        agg: sum
        expr: prior_games
      - name: completions
        type: simple
        agg: sum
        expr: completions
      - name: attempts
        type: simple
        agg: sum
        expr: attempts
      - name: completion_pct
        type: ratio
        numerator: completions
        denominator: attempts
      - name: passing_epa
        type: simple
        agg: sum
        expr: passing_epa
      - name: dropbacks
        type: simple
        agg: sum
        expr: dropbacks
      - name: epa_per_dropback
        type: ratio
        numerator: passing_epa
        denominator: dropbacks
      - name: rushing_yards
        type: simple
        agg: sum
        expr: rushing_yards
      - name: carries
        type: simple
        agg: sum
        expr: carries
      - name: yards_per_carry
        type: ratio
        numerator: rushing_yards
        denominator: carries
      - name: rushing_epa
        type: simple
        agg: sum
        expr: rushing_epa
      - name: epa_per_carry
        type: ratio
        numerator: rushing_epa
        denominator: carries
      - name: receiving_yards
        type: simple
        agg: sum
        expr: receiving_yards
      - name: targets
        type: simple
        agg: sum
        expr: targets
      - name: yards_per_target
        type: ratio
        numerator: receiving_yards
        denominator: targets
      - name: receiving_epa
        type: simple
        agg: sum
        expr: receiving_epa
      - name: epa_per_target
        type: ratio
        numerator: receiving_epa
        denominator: targets
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_game_roster_form.py::test_week_3_uses_season_roster_and_two_prior_appearances -v`

Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add models/gold/fact_game_roster_form.sql models/gold/_gold.yml tests/test_game_roster_form.py
git commit -m "Add game roster form Gold rows from season rosters and prior appearances."
```

---

### Task 2: Semantic view and dataset metrics

**Files:**
- Create: `models/semantic/sem_game_roster_form.sql`
- Modify: `models/semantic/_semantic.yml`
- Modify: `analytics/semantic_metrics.py`
- Modify: `tests/test_game_roster_form.py`
- Modify: `tests/test_semantic_layer.py`

**Interfaces:**
- Consumes: `fact_game_roster_form`
- Produces: `sem_game_roster_form` and `DATASET_METRICS["sem_game_roster_form"]`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_game_roster_form.py`:

```python
def test_semantic_roster_form_exposes_rate_inputs(tmp_path):
    con = build_from_frames(
        tmp_path,
        pbp=_pbp(),
        schedules=_schedules(),
        rosters=_rosters(),
    )
    try:
        row = con.execute(
            """
            SELECT
                SUM(passing_epa) / NULLIF(SUM(dropbacks), 0) AS epa_per_dropback,
                prior_games
            FROM sem_game_roster_form
            WHERE game_id = '2025_03_SF_SEA' AND player_id = '00-QB'
            GROUP BY prior_games
            """
        ).fetchone()
        assert row[1] == 2
        assert abs(row[0] - 0.5) < 1e-9
    finally:
        con.close()
```

Append to `tests/test_semantic_layer.py`:

```python
def test_roster_form_metrics_match_metricflow_ratio_names():
    from analytics.semantic_metrics import DATASET_METRICS

    form = {item["metric_name"]: item["expression"] for item in DATASET_METRICS["sem_game_roster_form"]}
    assert form["epa_per_dropback"] == "SUM(passing_epa) / NULLIF(SUM(dropbacks), 0)"
    assert form["yards_per_carry"] == "SUM(rushing_yards) / NULLIF(SUM(carries), 0)"
    assert form["yards_per_target"] == "SUM(receiving_yards) / NULLIF(SUM(targets), 0)"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_game_roster_form.py::test_semantic_roster_form_exposes_rate_inputs tests/test_semantic_layer.py::test_roster_form_metrics_match_metricflow_ratio_names -v`

Expected: FAIL because `sem_game_roster_form` and the dataset metrics are missing.

- [ ] **Step 3: Add the semantic view and metrics**

Create `models/semantic/sem_game_roster_form.sql`:

```sql
{{ config(enabled=var('has_pbp', false) and var('has_schedules', false) and var('has_rosters', false)) }}

select *
from {{ ref('fact_game_roster_form') }}
```

Add to `models/semantic/_semantic.yml`:

```yaml
  - name: sem_game_roster_form
    description: >
      Season roster players for a selected game, with each player's previous
      12 appearances before kickoff. Filter is_inactive to hide INA.
    columns: *meta_columns
```

Add to `analytics/semantic_metrics.py` before `DATASET_METRICS`:

```python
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
```

Add to `DATASET_METRICS`:

```python
    "sem_game_roster_form": ROSTER_FORM_METRICS,
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_game_roster_form.py tests/test_semantic_layer.py::test_roster_form_metrics_match_metricflow_ratio_names -v`

Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add models/semantic/sem_game_roster_form.sql models/semantic/_semantic.yml analytics/semantic_metrics.py tests/test_game_roster_form.py tests/test_semantic_layer.py
git commit -m "Expose game roster form through a semantic view and matching metrics."
```

---

### Task 3: Replace Superset dashboards

**Files:**
- Modify: `superset/seed_dashboards.py`
- Modify: `superset/_check_charts.py`
- Modify: `tests/test_seed_dashboards.py`

**Interfaces:**
- Consumes: `sem_game_roster_form`, `saved_metric()`, `dashboard_rows()`, `season_filter()`
- Produces: `DATASETS` including `sem_game_roster_form`; dashboard slug `game-roster-form`; `OFFENSE_POSITIONS`; `inactive_filter()`

- [ ] **Step 1: Write the failing tests**

Replace `tests/test_seed_dashboards.py` imports and add:

```python
from seed_dashboards import (  # noqa: E402
    DATASETS,
    OFFENSE_POSITIONS,
    SEMANTIC_SCHEMA,
    chart_form_data,
    dashboard_position,
    dashboard_rows,
    inactive_filter,
    saved_metric,
    season_filter,
)


def test_seed_datasets_include_roster_form():
    assert "sem_game_roster_form" in DATASETS
    assert all(name.startswith("sem_") for name in DATASETS)


def test_inactive_filter_defaults_to_active_rows():
    filt = inactive_filter([12])
    assert filt["name"] == "Inactive"
    assert filt["defaultDataMask"]["filterState"]["value"] == [False]


def test_offense_positions_match_spec():
    assert OFFENSE_POSITIONS == (
        "QB", "RB", "FB", "WR", "TE", "OL", "T", "G", "C", "OT", "OG", "K", "P", "LS"
    )
```

Keep the existing layout and metric-name tests.

- [ ] **Step 2: Run tests to verify they fail**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_seed_dashboards.py -v`

Expected: FAIL with import errors for `OFFENSE_POSITIONS` and `inactive_filter`.

- [ ] **Step 3: Rewrite the seed around one dashboard**

In `superset/seed_dashboards.py`:

1. Add `"sem_game_roster_form"` to `DATASETS`.
2. Add:

```python
OFFENSE_POSITIONS = (
    "QB", "RB", "FB", "WR", "TE", "OL", "T", "G", "C", "OT", "OG", "K", "P", "LS"
)


def inactive_filter(dataset_ids: list[int]) -> dict:
    return {
        "id": "NATIVE_FILTER-inactive",
        "name": "Inactive",
        "filterType": "filter_select",
        "targets": [
            {"datasetId": dataset_id, "column": {"name": "is_inactive"}}
            for dataset_id in dataset_ids
        ],
        "defaultDataMask": {
            "extraFormData": {"filters": [{"col": "is_inactive", "op": "IN", "val": [False]}]},
            "filterState": {"value": [False]},
            "ownState": {},
        },
        "cascadeParentIds": [],
        "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
        "controlValues": {
            "enableEmptyFilter": True,
            "defaultToFirstItem": False,
            "multiSelect": False,
            "searchAllOptions": True,
            "inverseSelection": False,
        },
        "type": "NATIVE_FILTER",
        "description": "Hide season-roster INA players",
    }


def position_filter(offense: bool) -> dict:
    return {
        "expressionType": "SIMPLE",
        "subject": "position",
        "operator": "IN" if offense else "NOT IN",
        "comparator": list(OFFENSE_POSITIONS),
        "clause": "WHERE",
    }


def team_side_filter(home: bool) -> dict:
    return {
        "expressionType": "SQL",
        "sqlExpression": (
            "roster_team_key = home_team" if home else "roster_team_key = away_team"
        ),
        "clause": "WHERE",
    }
```

3. Replace the dashboard creation block with:

```python
        form = tables["sem_game_roster_form"]
        offense_metrics = [
            saved_metric("prior_games"),
            saved_metric("player_passing_yards"),
            saved_metric("epa_per_dropback"),
            saved_metric("player_rushing_yards"),
            saved_metric("yards_per_carry"),
            saved_metric("player_receiving_yards"),
            saved_metric("yards_per_target"),
        ]
        defense_metrics = [
            saved_metric("prior_games"),
            saved_metric("tackles"),
            saved_metric("assisted_tackles"),
            saved_metric("player_sacks"),
            saved_metric("player_interceptions"),
            saved_metric("passes_defended"),
        ]
        groupby = ["player", "position", "roster_status", "is_inactive", "prior_games"]

        def roster_slice(name: str, offense: bool, home: bool):
            return _get_or_create_slice(
                db,
                Slice,
                form,
                name,
                "table",
                {
                    "query_mode": "aggregate",
                    "groupby": groupby,
                    "metrics": offense_metrics if offense else defense_metrics,
                    "adhoc_filters": [position_filter(offense), team_side_filter(home)],
                    "row_limit": 500,
                    "order_desc": True,
                },
            )

        charts = [
            roster_slice("Away offense", True, False),
            roster_slice("Home offense", True, True),
            roster_slice("Away defense", False, False),
            roster_slice("Home defense", False, True),
        ]
        _get_or_create_dashboard(
            db,
            Dashboard,
            "Game roster form",
            "game-roster-form",
            charts,
            "Select a game. Rosters are the season roster. Stats are each player's previous 12 appearances.\n\n"
            + REFRESH_NOTE,
            owner,
            position_json=dashboard_rows(
                [
                    [(charts[0].id, charts[0].slice_name, 6), (charts[1].id, charts[1].slice_name, 6)],
                    [(charts[2].id, charts[2].slice_name, 6), (charts[3].id, charts[3].slice_name, 6)],
                ],
                heights=[70, 70],
            ),
            native_filters=[
                season_filter([form.id], _latest_season()),
                inactive_filter([form.id]),
            ],
        )
        for slug in ("explore", "efficiency", "board", "recommendations", "nfl-teams", "player-stats"):
            old = db.session.query(Dashboard).filter_by(slug=slug).one_or_none()
            if old is not None:
                db.session.delete(old)
```

4. Keep `_deprecate_gold_datasets`. Add week and game native filters on `week` and `game_id` using the same `filter_select` shape as `season_filter`, without a default week or game so the user picks the matchup.

Update `superset/_check_charts.py` to request `http://127.0.0.1:8088/api/v1/dashboard/game-roster-form/charts`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_seed_dashboards.py tests/test_consumers_read_gold.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add superset/seed_dashboards.py superset/_check_charts.py tests/test_seed_dashboards.py models/gold/fact_game_roster_form.sql
git commit -m "Seed the game roster form dashboard and retire the old Superset pages."
```

---

### Task 4: Docs and local deploy

**Files:**
- Modify: `README.md`
- Modify: `.cursor/skills/html-duckdb-dashboard/SKILL.md`
- Modify: `.cursor/skills/html-duckdb-dashboard/reference.md`

**Interfaces:**
- Consumes: dashboard slug `game-roster-form`
- Produces: README and skill text that point at the new dashboard only

- [ ] **Step 1: Update the docs**

In `README.md`, replace the dashboard table with:

```markdown
| Dashboard | What it is |
| --- | --- |
| Game roster form | Select a game, see both clubs' season rosters, and read each player's previous 12 appearances. Inactive `INA` players are flagged and hidden by default. Open `/superset/dashboard/game-roster-form/` |
| SQL Lab | Ad-hoc SELECT on the semantic views (`sem_*`) |
```

In `.cursor/skills/html-duckdb-dashboard/SKILL.md`, replace the NFL team dashboard section with the game-roster-form slug, season-roster rule, prior-12 window, and INA filter. Change the open URL to `http://127.0.0.1:8088/superset/dashboard/game-roster-form/`.

In `.cursor/skills/html-duckdb-dashboard/reference.md`, replace the NFL team and Player stats rows with:

```markdown
| Game roster form | Superset slug `game-roster-form` | `sem_game_roster_form` | season, week, game, inactive |
```

- [ ] **Step 2: Run the focused tests**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_game_roster_form.py tests/test_seed_dashboards.py tests/test_semantic_layer.py tests/test_consumers_read_gold.py tests/test_posix_warehouse.py -q`

Expected: PASS

- [ ] **Step 3: Rebuild and deploy locally**

Run:

```powershell
.\.venv\Scripts\python.exe -m weekly.setup_duckdb
powershell -NoProfile -File superset\launch.ps1
```

Then recreate the seed container if launch does not reseed:

```powershell
docker compose -f superset/docker-compose.yml up -d --build
```

Open `http://127.0.0.1:8088/superset/dashboard/game-roster-form/`. Confirm a game can be selected, both rosters appear, `prior_games` is at most 12, and clearing the Inactive filter shows `INA` rows.

- [ ] **Step 4: Commit**

```powershell
git add README.md .cursor/skills/html-duckdb-dashboard/SKILL.md .cursor/skills/html-duckdb-dashboard/reference.md
git commit -m "Document the game roster form dashboard as the Superset entry point."
```
