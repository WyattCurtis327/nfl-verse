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


def season_filter(
    dataset_ids: list[int],
    season: int | None = None,
    scope_root: str = "ROOT_ID",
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
        "scope": {"rootPath": [scope_root], "excluded": []},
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


def inactive_filter(dataset_ids: list[int], scope_root: str = "ROOT_ID") -> dict:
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
        "scope": {"rootPath": [scope_root], "excluded": []},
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


def week_filter(dataset_ids: list[int], scope_root: str = "ROOT_ID") -> dict:
    return {
        "id": "NATIVE_FILTER-week",
        "name": "Week",
        "filterType": "filter_select",
        "targets": [
            {"datasetId": dataset_id, "column": {"name": "week"}} for dataset_id in dataset_ids
        ],
        "defaultDataMask": {"extraFormData": {}, "filterState": {}, "ownState": {}},
        "cascadeParentIds": ["NATIVE_FILTER-season"],
        "scope": {"rootPath": [scope_root], "excluded": []},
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


def game_filter(dataset_ids: list[int], scope_root: str = "ROOT_ID") -> dict:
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
        "scope": {"rootPath": [scope_root], "excluded": []},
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
            position_json=dashboard_tabs(
                [
                    {
                        "id": "preview",
                        "title": "Game roster form",
                        "rows": [
                            [
                                (charts[0].id, charts[0].slice_name, 6),
                                (charts[1].id, charts[1].slice_name, 6),
                            ],
                            [
                                (charts[2].id, charts[2].slice_name, 6),
                                (charts[3].id, charts[3].slice_name, 6),
                            ],
                        ],
                        "heights": [70, 70],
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
                season_filter([form.id], _latest_season(), scope_root="TAB-preview"),
                week_filter([form.id], scope_root="TAB-preview"),
                game_filter([form.id], scope_root="TAB-preview"),
                inactive_filter([form.id], scope_root="TAB-preview"),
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
