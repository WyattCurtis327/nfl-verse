"""Seeded Superset charts must point at their own dataset and sit on a layout."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "superset"))

from seed_dashboards import (  # noqa: E402
    DATASETS,
    SEMANTIC_SCHEMA,
    chart_form_data,
    dashboard_position,
    dashboard_rows,
    saved_metric,
    season_filter,
)


def test_bar_axis_is_not_also_a_series():
    """Timeseries charts put x_axis and groupby both into columns. Repeating the
    axis label makes Superset reject the query as a duplicate column."""
    payload = json.loads(
        chart_form_data(
            "echarts_timeseries_bar",
            4,
            x_axis="team",
            metrics=[{"label": "point_diff"}],
        )
    )
    assert "team" not in payload.get("groupby", [])
    payload = json.loads(
        chart_form_data("echarts_timeseries_bar", 4, x_axis="team")
    )
    assert payload["datasource"] == "4__table"
    assert payload["viz_type"] == "echarts_timeseries_bar"
    assert payload["x_axis"] == "team"


def test_dashboard_layout_places_every_chart():
    layout = json.loads(
        dashboard_position([(2, "Team offense EPA per play"), (6, "Live odds")])
    )
    assert layout["DASHBOARD_VERSION_KEY"] == "v2"
    placed = [
        node["meta"]["chartId"]
        for node in layout.values()
        if isinstance(node, dict) and node.get("type") == "CHART"
    ]
    assert placed == [2, 6]
    assert layout["GRID_ID"]["children"]


def test_dashboard_rows_share_a_row():
    layout = json.loads(
        dashboard_rows(
            [
                [(1, "Scoring margin", 12)],
                [(2, "Offensive efficiency", 6), (3, "Defensive efficiency", 6)],
            ],
            heights=[56, 50],
        )
    )
    assert layout["GRID_ID"]["children"] == ["ROW-1", "ROW-2"]
    assert layout["ROW-2"]["children"] == ["CHART-2", "CHART-3"]
    assert layout["CHART-2"]["meta"]["width"] == 6
    assert layout["CHART-3"]["meta"]["height"] == 50


def test_seed_datasets_are_semantic_views():
    assert SEMANTIC_SCHEMA == "semantic"
    assert DATASETS
    assert all(name.startswith("sem_") for name in DATASETS)
    assert saved_metric("off_epa_per_play") == "off_epa_per_play"


def test_season_filter_defaults_to_one_year():
    filt = season_filter([4, 9], season=2025)
    assert [target["datasetId"] for target in filt["targets"]] == [4, 9]
    assert filt["defaultDataMask"]["filterState"]["value"] == [2025]
    assert filt["controlValues"]["multiSelect"] is False
