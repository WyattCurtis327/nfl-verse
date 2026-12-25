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

NFL_DASHBOARD_NOTE = """Regular season. Use the Season filter for one year.

Scoring margin is points scored minus points allowed.
Offensive EPA is expected points added per pass or run. Higher is better.
Defensive EPA is expected points added by the opposing offense. Lower is better.
Pass versus rush splits that offensive EPA.
The heatmap and the trend are weekly net EPA (offense minus defense).
The table is the season line: record, points, and those rates.
Rates are play-weighted dataset metrics, not an average of each game's rate.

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
        con.execute("SET search_path = 'semantic,gold,silver_udm,silver_src,main'")
        row = con.execute("SELECT MAX(season) FROM sem_team_season").fetchone()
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

        points = tables["sem_team_game"]
        offense = points
        defense = points
        net = tables.get("sem_team_game_net") or points
        weekly = tables.get("sem_team_week") or net
        players = tables.get("sem_player_game") or points
        odds = tables.get("sem_game_line") or points
        picks = tables.get("sem_game_prediction") or points
        grades = tables.get("sem_prediction_grade") or points
        plays = tables.get("sem_pick") or points
        flags = tables.get("sem_unit_flag") or points

        metric_sum = saved_metric("point_diff")
        metric_off = saved_metric("off_epa_per_play")
        metric_def = saved_metric("def_epa_per_play")
        metric_net = saved_metric("net_epa")
        week_net = saved_metric("week_net_epa")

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
                "adhoc_filters": [reg_filter()],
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
                "adhoc_filters": [reg_filter()],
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
                "adhoc_filters": [reg_filter()],
            },
        )
        c_net = _get_or_create_slice(
            db,
            Slice,
            points,
            "Team net EPA",
            "echarts_timeseries_bar",
            {
                "x_axis": "team",
                "metrics": [metric_net],
                "orientation": "horizontal",
                "adhoc_filters": [reg_filter()],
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
                "metrics": [week_net],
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

        season_table = tables.get("sem_team_season") or points
        week_table = weekly
        margin = saved_metric("point_diff")
        off_epa = saved_metric("off_epa_per_play")
        def_epa = saved_metric("def_epa_per_play")
        pass_epa = saved_metric("pass_epa_per_play")
        rush_epa = saved_metric("rush_epa_per_play")
        c_margin = _get_or_create_slice(
            db,
            Slice,
            points,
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
                "adhoc_filters": [reg_filter()],
            },
        )
        c_off_eff = _get_or_create_slice(
            db,
            Slice,
            points,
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
                "adhoc_filters": [reg_filter()],
            },
        )
        c_def_eff = _get_or_create_slice(
            db,
            Slice,
            points,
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
                "adhoc_filters": [reg_filter()],
            },
        )
        c_pass_rush = _get_or_create_slice(
            db,
            Slice,
            points,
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
                "adhoc_filters": [reg_filter()],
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
                    [points.id, season_table.id, week_table.id],
                    _latest_season(),
                )
            ],
        )
        c_player_game_team = _get_or_create_slice(
            db,
            Slice,
            players,
            "Player stats by game-time team",
            "table",
            {
                "query_mode": "aggregate",
                "groupby": ["player", "game_team", "position"],
                "metrics": [
                    saved_metric("player_passing_yards"),
                    saved_metric("epa_per_dropback"),
                    saved_metric("player_rushing_yards"),
                    saved_metric("player_receiving_yards"),
                    saved_metric("tackles"),
                    saved_metric("player_sacks"),
                ],
                "adhoc_filters": [reg_filter()],
                "row_limit": 500,
                "order_desc": True,
            },
        )
        c_player_current_team = _get_or_create_slice(
            db,
            Slice,
            players,
            "Player stats by current team",
            "table",
            {
                "query_mode": "aggregate",
                "groupby": ["player", "current_team", "position"],
                "metrics": [
                    saved_metric("player_passing_yards"),
                    saved_metric("epa_per_dropback"),
                    saved_metric("player_rushing_yards"),
                    saved_metric("player_receiving_yards"),
                    saved_metric("tackles"),
                    saved_metric("player_sacks"),
                ],
                "adhoc_filters": [reg_filter()],
                "row_limit": 500,
                "order_desc": True,
            },
        )
        _get_or_create_dashboard(
            db,
            Dashboard,
            "Player stats",
            "player-stats",
            [c_player_game_team, c_player_current_team],
            (
                "Regular season. game_team is the team at kickoff. "
                "current_team is the latest roster team.\n\n" + REFRESH_NOTE
            ),
            owner,
            native_filters=[season_filter([players.id], _latest_season())],
        )
        _deprecate_gold_datasets(db, SqlaTable, Slice, database)
        db.session.commit()
        log.info("seeded NFL warehouse dashboards")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    seed()
