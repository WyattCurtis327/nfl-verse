"""Idempotent seed of the NFL warehouse database, datasets, and dashboards."""

from __future__ import annotations

import json
import logging
import os

from analytics.semantic_metrics import DATASET_METRICS

log = logging.getLogger("seed_dashboards")

WAREHOUSE_URI = "duckdb:////app/superset_home/nflverse.duckdb"
REFRESH_NOTE = "Refresh warehouse: http://127.0.0.1:8000"
SEMANTIC_SCHEMA = "semantic"
DATASETS = (
    "sem_game_roster_form",
    "sem_team_game",
    "sem_team_game_net",
    "sem_team_week",
    "sem_team_season",
    "sem_player_game",
    "sem_player",
    "sem_game",
    "sem_game_line",
    "sem_game_prediction",
    "sem_prediction_grade",
    "sem_nfelo_rating",
    "sem_pick",
    "sem_unit_flag",
)

OFFENSE_POSITIONS = (
    "QB", "RB", "FB", "WR", "TE", "OL", "T", "G", "C", "OT", "OG", "K", "P", "LS"
)

OLD_DASHBOARD_SLUGS = (
    "explore",
    "efficiency",
    "board",
    "recommendations",
    "nfl-teams",
    "player-stats",
)

NFL_TEAM_COLORS: dict[str, str] = {
    "ARI": "#97233F",
    "ATL": "#A71930",
    "BAL": "#241773",
    "BUF": "#00338D",
    "CAR": "#0085CA",
    "CHI": "#0B162A",
    "CIN": "#FB4F14",
    "CLE": "#311D00",
    "DAL": "#003594",
    "DEN": "#FB4F14",
    "DET": "#0076B6",
    "GB": "#203731",
    "HOU": "#03202F",
    "IND": "#002C5F",
    "JAX": "#006778",
    "KC": "#E31837",
    "LA": "#003594",
    "LAC": "#0080C6",
    "LV": "#000000",
    "MIA": "#008E97",
    "MIN": "#4F2683",
    "NE": "#002244",
    "NO": "#D3BC8D",
    "NYG": "#0B2265",
    "NYJ": "#125740",
    "PHI": "#004C54",
    "PIT": "#FFB612",
    "SEA": "#002244",
    "SF": "#AA0000",
    "TB": "#D50A0A",
    "TEN": "#4B92DB",
    "WAS": "#5A1414",
}

METRIC_SERIES_COLORS: dict[str, str] = {
    "pass_epa_per_play": "#2563EB",
    "Pass EPA per play": "#2563EB",
    "rush_epa_per_play": "#D97706",
    "Rush EPA per play": "#D97706",
    "pass_epa_allowed": "#DC2626",
    "Pass EPA allowed": "#DC2626",
    "rush_epa_allowed": "#64748B",
    "Rush EPA allowed": "#64748B",
    "avg_nfelo_base": "#475569",
    "Average nfelo base": "#475569",
    "avg_qb_adj": "#0D9488",
    "Average QB adjustment": "#0D9488",
}


def dashboard_label_colors() -> dict[str, str]:
    return {**NFL_TEAM_COLORS, **METRIC_SERIES_COLORS}


def _get_or_create_database(db, Database):
    existing = db.session.query(Database).filter_by(database_name="NFL warehouse").one_or_none()
    if existing:
        existing.sqlalchemy_uri = WAREHOUSE_URI
        existing.extra = json.dumps(
            {
                "allows_virtual_table_explore": True,
                "engine_params": {"connect_args": {"read_only": True}},
            }
        )
        return existing
    database = Database(
        database_name="NFL warehouse",
        sqlalchemy_uri=WAREHOUSE_URI,
        extra=json.dumps(
            {
                "allows_virtual_table_explore": True,
                "engine_params": {
                    "connect_args": {"read_only": True},
                    "execution_options": {},
                },
            }
        ),
    )
    db.session.add(database)
    db.session.flush()
    return database


def _get_or_create_table(db, SqlaTable, database, name: str):
    table = (
        db.session.query(SqlaTable)
        .filter_by(table_name=name, database_id=database.id)
        .one_or_none()
    )
    if table is None:
        table = SqlaTable(
            table_name=name,
            schema=SEMANTIC_SCHEMA,
            database=database,
            database_id=database.id,
        )
        db.session.add(table)
        db.session.flush()
    else:
        table.schema = SEMANTIC_SCHEMA
    try:
        table.fetch_metadata()
    except Exception as exc:  # noqa: BLE001
        log.warning("fetch_metadata %s: %s", name, exc)
    return table


def chart_form_data(viz_type: str, datasource_id: int, **extra) -> str:
    base = {
        "datasource": f"{datasource_id}__table",
        "viz_type": viz_type,
        "row_limit": 1000,
        "adhoc_filters": [],
    }
    base.update(extra)
    return json.dumps(base)


def saved_metric(name: str) -> str:
    return name


def reg_filter() -> dict:
    return {
        "expressionType": "SIMPLE",
        "subject": "game_type",
        "operator": "==",
        "comparator": "REG",
        "clause": "WHERE",
    }


def dashboard_rows(
    rows: list[list[tuple[int, str, int]]],
    heights: list[int] | None = None,
) -> str:
    """Superset v2 layout. Each row is (chart id, name, width) and widths in a row sum to 12."""
    row_ids = [f"ROW-{index}" for index in range(1, len(rows) + 1)]
    layout: dict = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
        "GRID_ID": {
            "type": "GRID",
            "id": "GRID_ID",
            "children": row_ids,
            "parents": ["ROOT_ID"],
        },
        "HEADER_ID": {"id": "HEADER_ID", "type": "HEADER", "meta": {"text": ""}},
    }
    for index, row in enumerate(rows, start=1):
        row_id = f"ROW-{index}"
        height = 50 if not heights else heights[index - 1]
        chart_keys = [f"CHART-{chart_id}" for chart_id, _name, _width in row]
        layout[row_id] = {
            "type": "ROW",
            "id": row_id,
            "children": chart_keys,
            "parents": ["ROOT_ID", "GRID_ID"],
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        }
        for chart_id, name, width in row:
            chart_key = f"CHART-{chart_id}"
            layout[chart_key] = {
                "type": "CHART",
                "id": chart_key,
                "children": [],
                "parents": ["ROOT_ID", "GRID_ID", row_id],
                "meta": {
                    "width": width,
                    "height": height,
                    "chartId": chart_id,
                    "sliceName": name,
                },
            }
    return json.dumps(layout)


def dashboard_position(charts: list[tuple[int, str]]) -> str:
    """One full-width chart per row. The grid reads this, not the slice association alone."""
    rows = [[(chart_id, name, 12)] for chart_id, name in charts]
    return dashboard_rows(rows)


def dashboard_tabs(tabs: list[dict]) -> str:
    """Superset v2 layout with one tab per section. Chart rows stay inside their tab."""
    tab_ids = [f"TAB-{tab['id']}" for tab in tabs]
    layout: dict = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["TABS-1"]},
        "TABS-1": {
            "type": "TABS",
            "id": "TABS-1",
            "children": tab_ids,
            "parents": ["ROOT_ID"],
            "meta": {},
        },
        "GRID_ID": {
            "type": "GRID",
            "id": "GRID_ID",
            "children": [],
            "parents": ["ROOT_ID"],
        },
        "HEADER_ID": {"id": "HEADER_ID", "type": "HEADER", "meta": {"text": ""}},
    }
    row_index = 1
    for tab in tabs:
        tab_id = f"TAB-{tab['id']}"
        children: list[str] = []
        if tab.get("markdown") or tab.get("iframe"):
            markdown_id = f"MARKDOWN-{tab['id']}"
            row_id = f"ROW-{tab['id']}"
            code = tab.get("markdown") or ""
            iframe = tab.get("iframe")
            if iframe:
                code = (
                    f"{code}\n\n"
                    f"[Open admin refresh]({iframe})\n\n"
                    "Use the buttons below to refresh play-by-play, schedules, "
                    "rosters, odds, or nfelo, then rebuild views.\n\n"
                    f'<iframe title="{tab["title"]}" src="{iframe}" '
                    'style="width:100%;height:720px;border:0;"></iframe>'
                )
            layout[row_id] = {
                "type": "ROW",
                "id": row_id,
                "children": [markdown_id],
                "parents": ["ROOT_ID", "TABS-1", tab_id],
                "meta": {"background": "BACKGROUND_TRANSPARENT"},
            }
            layout[markdown_id] = {
                "type": "MARKDOWN",
                "id": markdown_id,
                "children": [],
                "parents": ["ROOT_ID", "TABS-1", tab_id, row_id],
                "meta": {"width": 12, "height": 86, "code": code.strip()},
            }
            children.append(row_id)
        rows = tab.get("rows") or []
        heights = tab.get("heights")
        for local_index, row in enumerate(rows):
            row_id = f"ROW-{row_index}"
            height = 50 if not heights else heights[local_index]
            chart_keys = [f"CHART-{chart_id}" for chart_id, _name, _width in row]
            layout[row_id] = {
                "type": "ROW",
                "id": row_id,
                "children": chart_keys,
                "parents": ["ROOT_ID", "TABS-1", tab_id],
                "meta": {"background": "BACKGROUND_TRANSPARENT"},
            }
            for chart_id, name, width in row:
                chart_key = f"CHART-{chart_id}"
                layout[chart_key] = {
                    "type": "CHART",
                    "id": chart_key,
                    "children": [],
                    "parents": ["ROOT_ID", "TABS-1", tab_id, row_id],
                    "meta": {
                        "width": width,
                        "height": height,
                        "chartId": chart_id,
                        "sliceName": name,
                    },
                }
            children.append(row_id)
            row_index += 1
        layout[tab_id] = {
            "type": "TAB",
            "id": tab_id,
            "children": children,
            "parents": ["ROOT_ID", "TABS-1"],
            "meta": {"text": tab["title"]},
        }
    return json.dumps(layout)


def _scope(scope_root: str, excluded: list | None = None) -> dict:
    return {"rootPath": [scope_root], "excluded": list(excluded or [])}


def season_filter(
    dataset_ids: list[int],
    season: int | None = None,
    scope_root: str = "ROOT_ID",
    excluded: list | None = None,
) -> dict:
    mask: dict = {"extraFormData": {}, "filterState": {}, "ownState": {}}
    if season is not None:
        mask = {
            "extraFormData": {"filters": [{"col": "season", "op": "IN", "val": [season]}]},
            "filterState": {"value": [season]},
            "ownState": {},
        }
    return {
        "id": "NATIVE_FILTER-season",
        "name": "Season",
        "filterType": "filter_select",
        "targets": [
            {"datasetId": dataset_id, "column": {"name": "season"}} for dataset_id in dataset_ids
        ],
        "defaultDataMask": mask,
        "cascadeParentIds": [],
        "scope": _scope(scope_root, excluded),
        "controlValues": {
            "enableEmptyFilter": False,
            "defaultToFirstItem": False,
            "multiSelect": False,
            "searchAllOptions": True,
            "inverseSelection": False,
        },
        "type": "NATIVE_FILTER",
        "description": "Regular-season year",
    }


def inactive_filter(
    dataset_ids: list[int],
    scope_root: str = "ROOT_ID",
    excluded: list | None = None,
) -> dict:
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
        "scope": _scope(scope_root, excluded),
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


def week_filter(
    dataset_ids: list[int],
    scope_root: str = "ROOT_ID",
    excluded: list | None = None,
) -> dict:
    return {
        "id": "NATIVE_FILTER-week",
        "name": "Week",
        "filterType": "filter_select",
        "targets": [
            {"datasetId": dataset_id, "column": {"name": "week"}} for dataset_id in dataset_ids
        ],
        "defaultDataMask": {"extraFormData": {}, "filterState": {}, "ownState": {}},
        "cascadeParentIds": ["NATIVE_FILTER-season"],
        "scope": _scope(scope_root, excluded),
        "controlValues": {
            "enableEmptyFilter": True,
            "defaultToFirstItem": False,
            "multiSelect": False,
            "searchAllOptions": True,
            "inverseSelection": False,
        },
        "type": "NATIVE_FILTER",
        "description": "Season week",
    }


def game_filter(
    dataset_ids: list[int],
    scope_root: str = "ROOT_ID",
    excluded: list | None = None,
) -> dict:
    return {
        "id": "NATIVE_FILTER-game",
        "name": "Game",
        "filterType": "filter_select",
        "targets": [
            {"datasetId": dataset_id, "column": {"name": "game_label"}}
            for dataset_id in dataset_ids
        ],
        "defaultDataMask": {"extraFormData": {}, "filterState": {}, "ownState": {}},
        "cascadeParentIds": ["NATIVE_FILTER-season", "NATIVE_FILTER-week"],
        "scope": _scope(scope_root, excluded),
        "controlValues": {
            "enableEmptyFilter": True,
            "defaultToFirstItem": False,
            "multiSelect": False,
            "searchAllOptions": True,
            "inverseSelection": False,
        },
        "type": "NATIVE_FILTER",
        "description": "Away at home",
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


def equals_filter(column: str, value: str) -> dict:
    return {
        "expressionType": "SIMPLE",
        "subject": column,
        "operator": "==",
        "comparator": value,
        "clause": "WHERE",
    }


def position_in(values: list[str]) -> dict:
    return {
        "expressionType": "SIMPLE",
        "subject": "position",
        "operator": "IN",
        "comparator": values,
        "clause": "WHERE",
    }


def having_metric(expression: str) -> dict:
    return {
        "expressionType": "SQL",
        "sqlExpression": expression,
        "clause": "HAVING",
    }


def formula_annotation(name: str, value: str) -> dict:
    return {
        "name": name,
        "annotationType": "FORMULA",
        "value": value,
        "style": "dashed",
        "color": "#94A3B8",
        "width": 1.5,
        "show": True,
        "showLabel": True,
        "showMarkers": False,
    }


def _cell_bar(fmt: str) -> dict:
    return {"showCellBars": True, "d3NumberFormat": fmt, "alignPositiveNegative": False}


def _epa_column() -> dict:
    return {"d3NumberFormat": "+.3f", "colorPositiveNegative": True}


def _epa_rules(column: str, *, high: float, low: float) -> list[dict]:
    return [
        {"column": column, "operator": ">", "targetValue": high, "colorScheme": "#ACE1C4"},
        {"column": column, "operator": "<", "targetValue": low, "colorScheme": "#FBC8C4"},
    ]


def team_quadrant_params() -> dict:
    return {
        "series": "team",
        "entity": "team",
        "x": saved_metric("off_epa_per_play"),
        "y": saved_metric("def_epa_saved"),
        "size": saved_metric("off_plays"),
        "max_bubble_size": "28",
        "x_axis_label": "Offensive EPA / Play (higher = better)",
        "y_axis_label": "Defensive EPA Saved / Play (higher = better)",
        "x_axis_format": "+.3f",
        "y_axis_format": "+.3f",
        "show_legend": False,
        "adhoc_filters": [reg_filter()],
        "limit": 100,
        "row_limit": 100,
    }


def weekly_heatmap_params() -> dict:
    return {
        "x_axis": "week_label",
        "groupby": "team",
        "metric": saved_metric("week_net_epa"),
        "linear_color_scheme": "schemeRdYlGn",
        "normalize_across": "heatmap",
        "show_values": True,
        "y_axis_format": "+.2f",
        "sort_x_axis": "alpha_asc",
        "sort_y_axis": "value_desc",
        "row_limit": 1000,
    }


def pass_rush_params(*, defense: bool) -> dict:
    if defense:
        metrics = [saved_metric("pass_epa_allowed"), saved_metric("rush_epa_allowed")]
        order_desc = False
    else:
        metrics = [saved_metric("pass_epa_per_play"), saved_metric("rush_epa_per_play")]
        order_desc = True
    return {
        "x_axis": "team",
        "metrics": metrics,
        "orientation": "horizontal",
        "order_desc": order_desc,
        "y_axis_format": "+.3f",
        "show_legend": True,
        "adhoc_filters": [reg_filter()],
        "row_limit": 50,
        "annotation_layers": [formula_annotation("Even EPA", "0")],
    }


def nfelo_params() -> dict:
    return {
        "x_axis": "team",
        "metrics": [saved_metric("avg_nfelo_base"), saved_metric("avg_qb_adj")],
        "orientation": "horizontal",
        "stack": "Stack",
        "order_desc": True,
        "y_axis_format": ".1f",
        "show_legend": True,
        "row_limit": 50,
    }


def matchup_params() -> dict:
    return {
        "x_axis": "team",
        "metrics": [
            saved_metric("off_epa_per_play"),
            saved_metric("def_epa_saved"),
            saved_metric("pass_epa_per_play"),
            saved_metric("rush_epa_per_play"),
            saved_metric("success_rate"),
            saved_metric("success_rate_allowed"),
        ],
        "orientation": "horizontal",
        "show_legend": True,
        "y_axis_format": "+.3f",
        "adhoc_filters": [reg_filter()],
        "row_limit": 50,
        "annotation_layers": [formula_annotation("Even", "0")],
    }


def flag_table_params() -> dict:
    return {
        "query_mode": "raw",
        "all_columns": ["priority", "kind", "team", "opponent", "text"],
        "row_limit": 50,
        "page_length": 25,
        "order_by_cols": ['["priority", true]'],
    }


def player_bubble_params(kind: str) -> dict:
    if kind == "qb":
        x_metric, y_metric, size_metric = "dropbacks", "epa_per_dropback", "completion_pct"
        x_label, y_label = "Dropbacks", "EPA / dropback"
        filters = [
            reg_filter(),
            equals_filter("position", "QB"),
            having_metric("SUM(dropbacks) >= 100"),
        ]
    elif kind == "receiver":
        x_metric, y_metric, size_metric = "targets", "epa_per_target", "player_receiving_yards"
        x_label, y_label = "Targets", "EPA / target"
        filters = [
            reg_filter(),
            position_in(["WR", "TE"]),
            having_metric("SUM(targets) >= 35"),
        ]
    elif kind == "rusher":
        x_metric, y_metric, size_metric = "carries", "epa_per_carry", "player_rushing_yards"
        x_label, y_label = "Carries", "EPA / carry"
        filters = [
            reg_filter(),
            equals_filter("position", "RB"),
            having_metric("SUM(carries) >= 50"),
        ]
    else:
        raise ValueError(kind)
    return {
        "series": "current_team_key",
        "entity": "player",
        "x": saved_metric(x_metric),
        "y": saved_metric(y_metric),
        "size": saved_metric(size_metric),
        "max_bubble_size": "28",
        "x_axis_label": x_label,
        "y_axis_label": y_label,
        "x_axis_format": ",d",
        "y_axis_format": "+.3f",
        "show_legend": False,
        "adhoc_filters": filters,
        "limit": 500,
        "row_limit": 500,
        "annotation_layers": [formula_annotation("Even EPA", "0")],
    }


def grade_kpi_params(metric: str, fmt: str, subheader: str) -> dict:
    return {
        "metric": saved_metric(metric),
        "subheader": subheader,
        "y_axis_format": fmt,
        "adhoc_filters": [equals_filter("model_id", "ensemble")],
    }


def model_bar_params() -> dict:
    return {
        "x_axis": "model_id",
        "metrics": [saved_metric("ats_rate"), saved_metric("ou_rate")],
        "order_desc": True,
        "y_axis_format": ".1%",
        "truncateYAxis": True,
        "y_axis_bounds": [0.4, 0.7],
        "show_legend": True,
        "annotation_layers": [formula_annotation("52.4% breakeven (-110)", "0.524")],
        "row_limit": 50,
    }


def plays_table_params() -> dict:
    return {
        "query_mode": "raw",
        "all_columns": [
            "game",
            "market",
            "pick",
            "line",
            "confidence",
            "models_agree",
            "n_base_models",
        ],
        "order_by_cols": ['["confidence", false]'],
        "row_limit": 100,
        "page_length": 25,
        "column_config": {
            "confidence": {"showCellBars": True, "d3NumberFormat": ".1%"},
            "line": {"d3NumberFormat": "+.1f"},
            "models_agree": {"d3NumberFormat": ",d"},
            "n_base_models": {"d3NumberFormat": ",d"},
        },
        "conditional_formatting": [
            {
                "column": "confidence",
                "operator": "≥",
                "targetValue": 0.60,
                "colorScheme": "#ACE1C4",
            }
        ],
    }


def roster_table_params(offense: bool, home: bool) -> dict:
    offense_metrics = [
        saved_metric("prior_games"),
        saved_metric("player_passing_yards"),
        saved_metric("epa_per_dropback"),
        saved_metric("player_rushing_yards"),
        saved_metric("yards_per_carry"),
        saved_metric("epa_per_carry"),
        saved_metric("player_receiving_yards"),
        saved_metric("yards_per_target"),
        saved_metric("epa_per_target"),
    ]
    defense_metrics = [
        saved_metric("prior_games"),
        saved_metric("tackles"),
        saved_metric("assisted_tackles"),
        saved_metric("player_sacks"),
        saved_metric("player_interceptions"),
        saved_metric("passes_defended"),
    ]
    if offense:
        column_config = {
            "player_passing_yards": _cell_bar(",d"),
            "player_rushing_yards": _cell_bar(",d"),
            "player_receiving_yards": _cell_bar(",d"),
            "epa_per_dropback": _epa_column(),
            "epa_per_carry": _epa_column(),
            "epa_per_target": _epa_column(),
            "yards_per_carry": {"d3NumberFormat": ".1f"},
            "yards_per_target": {"d3NumberFormat": ".1f"},
        }
        rules = (
            _epa_rules("epa_per_dropback", high=0.05, low=-0.05)
            + _epa_rules("epa_per_carry", high=0.0, low=0.0)
            + _epa_rules("epa_per_target", high=0.15, low=0.0)
        )
        metrics = offense_metrics
    else:
        column_config = {
            "tackles": _cell_bar(",d"),
            "player_sacks": _cell_bar(".1f"),
        }
        rules = []
        metrics = defense_metrics
    return {
        "query_mode": "aggregate",
        "groupby": ["player", "position", "roster_status", "is_inactive", "prior_games"],
        "metrics": metrics,
        "adhoc_filters": [position_filter(offense), team_side_filter(home)],
        "row_limit": 500,
        "order_desc": True,
        "page_length": 25,
        "show_cell_bars": True,
        "color_pn": True,
        "column_config": column_config,
        "conditional_formatting": rules,
    }


def _column_names(table) -> list[str]:
    return [col.column_name for col in list(getattr(table, "columns", None) or [])]


def _get_or_create_slice(db, Slice, table, name: str, viz_type: str, params: dict):
    slc = (
        db.session.query(Slice)
        .filter_by(slice_name=name)
        .order_by(Slice.id)
        .first()
    )
    payload = chart_form_data(viz_type, table.id, **params)
    if slc:
        slc.viz_type = viz_type
        slc.params = payload
        slc.datasource_id = table.id
        slc.datasource_type = "table"
        slc.datasource_name = table.table_name
        return slc
    slc = Slice(
        slice_name=name,
        viz_type=viz_type,
        datasource_type="table",
        datasource_id=table.id,
        datasource_name=table.table_name,
        params=payload,
    )
    db.session.add(slc)
    db.session.flush()
    return slc


def _get_or_create_dashboard(
    db,
    Dashboard,
    title: str,
    slug: str,
    slices: list,
    markdown: str,
    owner=None,
    *,
    position_json: str | None = None,
    native_filters: list | None = None,
):
    dash = db.session.query(Dashboard).filter_by(slug=slug).one_or_none()
    if dash is None:
        dash = Dashboard(dashboard_title=title, slug=slug)
        db.session.add(dash)
        db.session.flush()
    dash.dashboard_title = title
    dash.slices = slices
    dash.position_json = position_json or dashboard_position(
        [(slc.id, slc.slice_name) for slc in slices]
    )
    dash.published = True
    if owner is not None:
        dash.owners = [owner]
    meta = {
        "refresh_frequency": 0,
        "timed_refresh_immune_slices": [],
        "expanded_slices": {},
        "label_colors": dashboard_label_colors(),
        "color_scheme": "supersetColors",
        "shared_label_colors": {},
        "cross_filters_enabled": True,
        "native_filter_configuration": native_filters or [],
        "refresh_note": markdown,
    }
    dash.json_metadata = json.dumps(meta)
    dash.description = markdown
    return dash


def _sync_dataset_metrics(db, SqlMetric, table, specs) -> None:
    existing = {metric.metric_name: metric for metric in list(getattr(table, "metrics", None) or [])}
    keep = {spec["metric_name"] for spec in specs}
    for spec in specs:
        metric = existing.get(spec["metric_name"])
        if metric is None:
            metric = SqlMetric(metric_name=spec["metric_name"], table=table)
            db.session.add(metric)
        metric.expression = spec["expression"]
        metric.verbose_name = spec.get("verbose_name") or spec["metric_name"]
        metric.description = spec.get("description")
        if spec.get("d3format"):
            metric.d3format = spec["d3format"]
    for name, metric in existing.items():
        if name not in keep and name != "count":
            db.session.delete(metric)


def _deprecate_gold_datasets(db, SqlaTable, Slice, database) -> None:
    gold_tables = (
        db.session.query(SqlaTable)
        .filter_by(database_id=database.id, schema="gold")
        .all()
    )
    gold_ids = [table.id for table in gold_tables]
    if gold_ids:
        stale = (
            db.session.query(Slice)
            .filter(Slice.datasource_type == "table", Slice.datasource_id.in_(gold_ids))
            .all()
        )
        for slc in stale:
            db.session.delete(slc)
        for table in gold_tables:
            db.session.delete(table)
        log.info("removed %s Gold datasets from Superset", len(gold_tables))


def _latest_season() -> int | None:
    path = os.environ.get("SUPERSET_DUCKDB", "")
    if not path or not os.path.exists(path):
        return None
    import duckdb

    con = duckdb.connect(path, read_only=True)
    try:
        con.execute("SET search_path = 'semantic,gold,silver,bronze,main'")
        row = con.execute("SELECT MAX(season) FROM sem_game_roster_form").fetchone()
    except Exception:  # noqa: BLE001
        return None
    finally:
        con.close()
    if not row or row[0] is None:
        return None
    return int(row[0])


def seed() -> None:
    from superset.app import create_app

    app = create_app()
    with app.app_context():
        from superset.extensions import db
        from superset.models.core import Database
        from superset.models.dashboard import Dashboard
        from superset.models.slice import Slice

        try:
            from superset.connectors.sqla.models import SqlaTable, SqlMetric
        except ImportError:
            from superset.models.core import SqlaTable  # type: ignore[attr-defined]
            SqlMetric = None  # type: ignore[assignment]

        from superset import security_manager

        database = _get_or_create_database(db, Database)
        tables = {name: _get_or_create_table(db, SqlaTable, database, name) for name in DATASETS}
        if SqlMetric is not None:
            for name, table in tables.items():
                _sync_dataset_metrics(db, SqlMetric, table, DATASET_METRICS.get(name, ()))
        owner = security_manager.find_user(username=os.environ.get("ADMIN_USERNAME", "admin"))

        form = tables["sem_game_roster_form"]
        team_game = tables["sem_team_game"]
        team_week = tables["sem_team_week"]
        nfelo = tables["sem_nfelo_rating"]
        flags = tables["sem_unit_flag"]
        players = tables["sem_player_game"]
        grades = tables["sem_prediction_grade"]
        picks = tables["sem_pick"]

        def make(table, name: str, viz_type: str, params: dict):
            return _get_or_create_slice(db, Slice, table, name, viz_type, params)

        quadrant = make(
            team_game,
            "Team efficiency quadrant",
            "bubble",
            team_quadrant_params(),
        )
        heatmap = make(
            team_week,
            "Weekly net EPA form",
            "heatmap_v2",
            weekly_heatmap_params(),
        )
        pass_rush_off = make(
            team_game,
            "Offensive pass vs rush EPA",
            "echarts_timeseries_bar",
            pass_rush_params(defense=False),
        )
        pass_rush_def = make(
            team_game,
            "Defensive pass vs rush EPA allowed",
            "echarts_timeseries_bar",
            pass_rush_params(defense=True),
        )
        nfelo_bar = make(
            nfelo,
            "nfelo power and QB adjustment",
            "echarts_timeseries_bar",
            nfelo_params(),
        )
        matchup = make(
            team_game,
            "Matchup efficiency",
            "echarts_timeseries_bar",
            matchup_params(),
        )
        flag_table = make(flags, "Matchup flags", "table", flag_table_params())
        away_off = make(form, "Away offense", "table", roster_table_params(True, False))
        home_off = make(form, "Home offense", "table", roster_table_params(True, True))
        away_def = make(form, "Away defense", "table", roster_table_params(False, False))
        home_def = make(form, "Home defense", "table", roster_table_params(False, True))
        qb_bubble = make(players, "QB efficiency", "bubble", player_bubble_params("qb"))
        receiver_bubble = make(
            players, "Receiver efficiency", "bubble", player_bubble_params("receiver")
        )
        rusher_bubble = make(
            players, "Rusher efficiency", "bubble", player_bubble_params("rusher")
        )
        ats_kpi = make(
            grades,
            "Ensemble ATS rate",
            "big_number_total",
            grade_kpi_params("ats_rate", ".1%", "Share of non-push spread decisions"),
        )
        ou_kpi = make(
            grades,
            "Ensemble over/under rate",
            "big_number_total",
            grade_kpi_params("ou_rate", ".1%", "Share of non-push total decisions"),
        )
        graded_kpi = make(
            grades,
            "Ensemble graded games",
            "big_number_total",
            grade_kpi_params("graded_games", ",d", "Graded games"),
        )
        model_bar = make(
            grades,
            "Model ATS and over/under",
            "echarts_timeseries_bar",
            model_bar_params(),
        )
        plays = make(picks, "Weekly plays", "table", plays_table_params())
        charts = [
            quadrant,
            heatmap,
            pass_rush_off,
            pass_rush_def,
            nfelo_bar,
            matchup,
            flag_table,
            away_off,
            home_off,
            away_def,
            home_def,
            qb_bubble,
            receiver_bubble,
            rusher_bubble,
            ats_kpi,
            ou_kpi,
            graded_kpi,
            model_bar,
            plays,
        ]
        league_ids = [quadrant.id, heatmap.id, pass_rush_off.id, pass_rush_def.id, nfelo_bar.id]
        player_ids = [qb_bubble.id, receiver_bubble.id, rusher_bubble.id]
        season_ids = [
            team_game.id,
            team_week.id,
            nfelo.id,
            form.id,
            flags.id,
            players.id,
            grades.id,
            picks.id,
        ]
        _get_or_create_dashboard(
            db,
            Dashboard,
            "NFL visuals",
            "game-roster-form",
            charts,
            "League rates are play-weighted. Roster stats are each player's previous 12 appearances.\n\n"
            + REFRESH_NOTE,
            owner,
            position_json=dashboard_tabs(
                [
                    {
                        "id": "league",
                        "title": "League efficiency",
                        "rows": [
                            [
                                (quadrant.id, quadrant.slice_name, 6),
                                (heatmap.id, heatmap.slice_name, 6),
                            ],
                            [
                                (pass_rush_off.id, pass_rush_off.slice_name, 6),
                                (pass_rush_def.id, pass_rush_def.slice_name, 6),
                            ],
                            [(nfelo_bar.id, nfelo_bar.slice_name, 12)],
                        ],
                        "heights": [56, 80, 80],
                    },
                    {
                        "id": "matchup",
                        "title": "Game roster form",
                        "rows": [
                            [
                                (matchup.id, matchup.slice_name, 8),
                                (flag_table.id, flag_table.slice_name, 4),
                            ],
                            [
                                (away_off.id, away_off.slice_name, 6),
                                (home_off.id, home_off.slice_name, 6),
                            ],
                            [
                                (away_def.id, away_def.slice_name, 6),
                                (home_def.id, home_def.slice_name, 6),
                            ],
                        ],
                        "heights": [36, 70, 70],
                    },
                    {
                        "id": "players",
                        "title": "Player efficiency",
                        "rows": [
                            [
                                (qb_bubble.id, qb_bubble.slice_name, 4),
                                (receiver_bubble.id, receiver_bubble.slice_name, 4),
                                (rusher_bubble.id, rusher_bubble.slice_name, 4),
                            ]
                        ],
                        "heights": [56],
                    },
                    {
                        "id": "plays",
                        "title": "Plays and grades",
                        "rows": [
                            [
                                (ats_kpi.id, ats_kpi.slice_name, 4),
                                (ou_kpi.id, ou_kpi.slice_name, 4),
                                (graded_kpi.id, graded_kpi.slice_name, 4),
                            ],
                            [
                                (model_bar.id, model_bar.slice_name, 7),
                                (plays.id, plays.slice_name, 5),
                            ],
                        ],
                        "heights": [24, 56],
                    },
                    {
                        "id": "admin",
                        "title": "Admin",
                        "markdown": (
                            "## Admin\n\n"
                            "Refresh data sources. The host page on port 8000 must be running."
                        ),
                        "iframe": "http://127.0.0.1:8000/?embed=1",
                    },
                ]
            ),
            native_filters=[
                season_filter(season_ids, _latest_season()),
                week_filter(
                    [team_game.id, form.id, flags.id, picks.id],
                    excluded=league_ids + player_ids,
                ),
                game_filter(
                    [form.id, team_game.id, flags.id],
                    scope_root="TAB-matchup",
                ),
                inactive_filter([form.id], scope_root="TAB-matchup"),
            ],
        )
        for slug in OLD_DASHBOARD_SLUGS:
            old = db.session.query(Dashboard).filter_by(slug=slug).one_or_none()
            if old is not None:
                db.session.delete(old)
        keep_ids = {chart.id for chart in charts}
        for slc in db.session.query(Slice).all():
            if slc.id not in keep_ids:
                db.session.delete(slc)
        _deprecate_gold_datasets(db, SqlaTable, Slice, database)
        db.session.commit()
        log.info("seeded NFL warehouse dashboards")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    seed()
