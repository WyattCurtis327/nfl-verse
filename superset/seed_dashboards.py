"""Idempotent seed of the NFL warehouse database, datasets, and dashboards."""

from __future__ import annotations

import json
import logging
import os

log = logging.getLogger("seed_dashboards")

WAREHOUSE_URI = "duckdb:////app/superset_home/nflverse.duckdb"
REFRESH_NOTE = "Refresh warehouse: http://127.0.0.1:8000"
DATASETS = (
    "explore_points",
    "team_offense",
    "team_defense",
    "explore_net",
    "weekly_net",
    "team_season",
    "board_odds",
    "board_picks",
    "board_grades",
    "plays",
    "unit_flags",
)

NFL_DASHBOARD_NOTE = """Regular season. Use the Season filter for one year.

Scoring margin is points scored minus points allowed.
Offensive EPA is expected points added per pass or run. Higher is better.
Defensive EPA is expected points added by the opposing offense. Lower is better.
Pass versus rush splits that offensive EPA.
The heatmap and the trend are net EPA (offense minus defense) by week.
The table is the season line: record, points, and those rates.
Rates are play-weighted, not an average of each game's rate.

Refresh warehouse: http://127.0.0.1:8000"""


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
                "engine_params": {"connect_args": {"read_only": True}},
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
            schema=None,
            database=database,
            database_id=database.id,
        )
        db.session.add(table)
        db.session.flush()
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


def simple_metric(column: str, aggregate: str = "AVG", col_type: str = "DOUBLE") -> dict:
    return {
        "expressionType": "SIMPLE",
        "column": {"column_name": column, "type": col_type},
        "aggregate": aggregate,
        "label": column,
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


def season_filter(dataset_ids: list[int], season: int | None = None) -> dict:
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
        "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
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


def _column_names(table) -> list[str]:
    return [col.column_name for col in list(getattr(table, "columns", None) or [])]


def _get_or_create_slice(db, Slice, table, name: str, viz_type: str, params: dict):
    slc = db.session.query(Slice).filter_by(slice_name=name).one_or_none()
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
        "label_colors": {},
        "color_scheme": "supersetColors",
        "shared_label_colors": {},
        "cross_filters_enabled": True,
        "native_filter_configuration": native_filters or [],
        "refresh_note": markdown,
    }
    dash.json_metadata = json.dumps(meta)
    dash.description = markdown
    return dash


def _latest_season() -> int | None:
    path = os.environ.get("SUPERSET_DUCKDB", "")
    if not path or not os.path.exists(path):
        return None
    import duckdb

    con = duckdb.connect(path, read_only=True)
    try:
        row = con.execute("SELECT MAX(season) FROM team_season").fetchone()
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
            from superset.connectors.sqla.models import SqlaTable
        except ImportError:
            from superset.models.core import SqlaTable  # type: ignore[attr-defined]

        from superset import security_manager

        database = _get_or_create_database(db, Database)
        tables = {name: _get_or_create_table(db, SqlaTable, database, name) for name in DATASETS}
        owner = security_manager.find_user(username=os.environ.get("ADMIN_USERNAME", "admin"))

        points = tables["explore_points"]
        offense = tables.get("team_offense") or points
        defense = tables.get("team_defense") or points
        net = tables.get("explore_net") or points
        weekly = tables.get("weekly_net") or net
        odds = tables.get("board_odds") or points
        picks = tables.get("board_picks") or points
        grades = tables.get("board_grades") or points
        plays = tables.get("plays") or points
        flags = tables.get("unit_flags") or points

        metric_sum = {
            "expressionType": "SIMPLE",
            "column": {"column_name": "point_diff", "type": "BIGINT"},
            "aggregate": "SUM",
            "label": "point_diff",
        }
        metric_off = {
            "expressionType": "SIMPLE",
            "column": {"column_name": "off_epa_per_play", "type": "DOUBLE"},
            "aggregate": "AVG",
            "label": "off_epa_per_play",
        }
        metric_def = {
            "expressionType": "SIMPLE",
            "column": {"column_name": "def_epa_per_play", "type": "DOUBLE"},
            "aggregate": "AVG",
            "label": "def_epa_per_play",
        }
        metric_net = {
            "expressionType": "SIMPLE",
            "column": {"column_name": "net_epa", "type": "DOUBLE"},
            "aggregate": "AVG",
            "label": "net_epa",
        }

        c_points = _get_or_create_slice(
            db,
            Slice,
            points,
            "Team point differential",
            "echarts_timeseries_bar",
            {
                "x_axis": "team",
                "metrics": [metric_sum],
                "orientation": "horizontal",
            },
        )
        c_off = _get_or_create_slice(
            db,
            Slice,
            offense,
            "Team offense EPA per play",
            "echarts_timeseries_bar",
            {
                "x_axis": "team",
                "metrics": [metric_off],
                "orientation": "horizontal",
            },
        )
        c_def = _get_or_create_slice(
            db,
            Slice,
            defense,
            "Team defense EPA per play",
            "echarts_timeseries_bar",
            {
                "x_axis": "team",
                "metrics": [metric_def],
                "orientation": "horizontal",
            },
        )
        c_net = _get_or_create_slice(
            db,
            Slice,
            net,
            "Team net EPA",
            "echarts_timeseries_bar",
            {
                "x_axis": "team",
                "metrics": [metric_net],
                "orientation": "horizontal",
            },
        )
        c_eff = _get_or_create_slice(
            db,
            Slice,
            weekly,
            "Efficiency net EPA",
            "echarts_timeseries_bar",
            {
                "x_axis": "team",
                "metrics": [metric_net],
                "orientation": "horizontal",
            },
        )
        c_odds = _get_or_create_slice(
            db, Slice, odds, "Live odds", "table", {"all_columns": _column_names(odds), "query_mode": "raw"}
        )
        c_picks = _get_or_create_slice(
            db, Slice, picks, "Latest picks", "table", {"all_columns": _column_names(picks), "query_mode": "raw"}
        )
        c_grades = _get_or_create_slice(
            db,
            Slice,
            grades,
            "ATS and O-U grades",
            "table",
            {"all_columns": _column_names(grades), "query_mode": "raw"},
        )
        c_plays = _get_or_create_slice(
            db, Slice, plays, "Plays", "table", {"all_columns": _column_names(plays), "query_mode": "raw"}
        )
        c_flags = _get_or_create_slice(
            db,
            Slice,
            flags,
            "Team/unit flags",
            "table",
            {"all_columns": _column_names(flags), "query_mode": "raw"},
        )

        season_table = tables.get("team_season") or points
        week_table = weekly
        margin = simple_metric("point_diff")
        off_epa = simple_metric("off_epa_per_play")
        def_epa = simple_metric("def_epa_per_play")
        pass_epa = simple_metric("pass_epa_per_play")
        rush_epa = simple_metric("rush_epa_per_play")
        week_net = simple_metric("net_epa")
        c_margin = _get_or_create_slice(
            db,
            Slice,
            season_table,
            "Scoring margin",
            "echarts_timeseries_bar",
            {
                "x_axis": "team",
                "metrics": [margin],
                "orientation": "horizontal",
                "x_axis_sort": "point_diff",
                "x_axis_sort_asc": False,
                "y_axis_format": "+,.0f",
                "show_legend": False,
            },
        )
        c_off_eff = _get_or_create_slice(
            db,
            Slice,
            season_table,
            "Offensive efficiency",
            "echarts_timeseries_bar",
            {
                "x_axis": "team",
                "metrics": [off_epa],
                "orientation": "horizontal",
                "x_axis_sort": "off_epa_per_play",
                "x_axis_sort_asc": False,
                "y_axis_format": "+.3f",
                "show_legend": False,
            },
        )
        c_def_eff = _get_or_create_slice(
            db,
            Slice,
            season_table,
            "Defensive efficiency",
            "echarts_timeseries_bar",
            {
                "x_axis": "team",
                "metrics": [def_epa],
                "orientation": "horizontal",
                "x_axis_sort": "def_epa_per_play",
                "x_axis_sort_asc": True,
                "y_axis_format": "+.3f",
                "show_legend": False,
            },
        )
        c_pass_rush = _get_or_create_slice(
            db,
            Slice,
            season_table,
            "Pass versus rush efficiency",
            "echarts_timeseries_bar",
            {
                "x_axis": "team",
                "metrics": [pass_epa, rush_epa],
                "groupby": [],
                "orientation": "horizontal",
                "x_axis_sort": "pass_epa_per_play",
                "x_axis_sort_asc": False,
                "y_axis_format": "+.3f",
                "show_legend": True,
            },
        )
        c_heat = _get_or_create_slice(
            db,
            Slice,
            week_table,
            "Weekly efficiency heatmap",
            "heatmap_v2",
            {
                "x_axis": "week_label",
                "groupby": "team",
                "metric": week_net,
                "row_limit": 10000,
                "sort_x_axis": "alpha_asc",
                "sort_y_axis": "alpha_asc",
                "normalize_across": "heatmap",
                "legend_type": "continuous",
                "linear_color_scheme": "blue_white_red",
                "show_legend": True,
                "show_values": False,
            },
        )
        c_trend = _get_or_create_slice(
            db,
            Slice,
            week_table,
            "Weekly efficiency trend",
            "echarts_timeseries_line",
            {
                "x_axis": "week_label",
                "metrics": [week_net],
                "groupby": ["team"],
                "row_limit": 10000,
                "y_axis_format": "+.3f",
                "rich_tooltip": True,
                "zoomable": True,
                "markerEnabled": False,
                "show_legend": True,
            },
        )
        stat_columns = [
            "season",
            "team",
            "wins",
            "losses",
            "ties",
            "points_for",
            "points_against",
            "point_diff",
            "ppg",
            "papg",
            "off_epa_per_play",
            "def_epa_per_play",
            "net_epa",
            "pass_epa_per_play",
            "rush_epa_per_play",
            "success_rate",
            "yards_per_play",
            "takeaways",
        ]
        present = set(_column_names(season_table))
        c_stat = _get_or_create_slice(
            db,
            Slice,
            season_table,
            "Season stat line",
            "table",
            {
                "all_columns": [name for name in stat_columns if not present or name in present],
                "query_mode": "raw",
                "order_by_cols": ['["net_epa", false]'],
                "row_limit": 500,
                "column_config": {
                    "point_diff": {"d3NumberFormat": "+,.0f"},
                    "ppg": {"d3NumberFormat": ".1f"},
                    "papg": {"d3NumberFormat": ".1f"},
                    "off_epa_per_play": {"d3NumberFormat": "+.3f"},
                    "def_epa_per_play": {"d3NumberFormat": "+.3f"},
                    "net_epa": {"d3NumberFormat": "+.3f"},
                    "pass_epa_per_play": {"d3NumberFormat": "+.3f"},
                    "rush_epa_per_play": {"d3NumberFormat": "+.3f"},
                    "success_rate": {"d3NumberFormat": ".1%"},
                    "yards_per_play": {"d3NumberFormat": ".2f"},
                },
            },
        )

        _get_or_create_dashboard(
            db,
            Dashboard,
            "Explore",
            "explore",
            [c_points, c_off, c_def, c_net],
            REFRESH_NOTE,
            owner,
        )
        _get_or_create_dashboard(
            db, Dashboard, "Efficiency", "efficiency", [c_eff], REFRESH_NOTE, owner
        )
        _get_or_create_dashboard(
            db,
            Dashboard,
            "Board",
            "board",
            [c_odds, c_picks, c_grades],
            REFRESH_NOTE,
            owner,
        )
        _get_or_create_dashboard(
            db,
            Dashboard,
            "Recommendations",
            "recommendations",
            [c_plays, c_flags],
            REFRESH_NOTE,
            owner,
        )
        nfl_charts = [c_margin, c_off_eff, c_def_eff, c_pass_rush, c_heat, c_trend, c_stat]
        _get_or_create_dashboard(
            db,
            Dashboard,
            "NFL team dashboard",
            "nfl-teams",
            nfl_charts,
            NFL_DASHBOARD_NOTE,
            owner,
            position_json=dashboard_rows(
                [
                    [(c_margin.id, c_margin.slice_name, 12)],
                    [
                        (c_off_eff.id, c_off_eff.slice_name, 6),
                        (c_def_eff.id, c_def_eff.slice_name, 6),
                    ],
                    [(c_pass_rush.id, c_pass_rush.slice_name, 12)],
                    [(c_heat.id, c_heat.slice_name, 12)],
                    [(c_trend.id, c_trend.slice_name, 12)],
                    [(c_stat.id, c_stat.slice_name, 12)],
                ],
                heights=[56, 50, 56, 70, 50, 55],
            ),
            native_filters=[
                season_filter(
                    [season_table.id, week_table.id],
                    _latest_season(),
                )
            ],
        )
        db.session.commit()
        log.info("seeded NFL warehouse dashboards")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    seed()
