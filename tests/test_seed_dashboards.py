"""Seeded Superset charts must point at their own dataset and sit on a layout."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "superset"))

from seed_dashboards import (  # noqa: E402
    DATASETS,
    NFL_TEAM_COLORS,
    OFFENSE_POSITIONS,
    SEMANTIC_SCHEMA,
    chart_form_data,
    dashboard_label_colors,
    dashboard_position,
    dashboard_rows,
    dashboard_tabs,
    inactive_filter,
    formula_annotation,
    model_bar_params,
    pass_rush_params,
    player_bubble_params,
    roster_table_params,
    saved_metric,
    season_filter,
    team_quadrant_params,
    weekly_heatmap_params,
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


def test_dashboard_tabs_include_admin_refresh():
    layout = json.loads(
        dashboard_tabs(
            [
                {
                    "id": "preview",
                    "title": "Game roster form",
                    "rows": [[(1, "Away offense", 6), (2, "Home offense", 6)]],
                    "heights": [70],
                },
                {
                    "id": "admin",
                    "title": "Admin",
                    "markdown": "Refresh data sources",
                    "iframe": "http://127.0.0.1:8000/?embed=1",
                },
            ]
        )
    )
    assert layout["ROOT_ID"]["children"] == ["TABS-1"]
    assert layout["TABS-1"]["children"] == ["TAB-preview", "TAB-admin"]
    assert layout["TAB-admin"]["meta"]["text"] == "Admin"
    markdown = layout["MARKDOWN-admin"]["meta"]["code"]
    assert "Refresh data sources" in markdown
    assert "http://127.0.0.1:8000/?embed=1" in markdown
    assert layout["TAB-admin"]["children"] == ["ROW-admin"]
    assert layout["TAB-preview"]["children"] == ["ROW-1"]


def test_label_colors_cover_every_franchise():
    assert len(NFL_TEAM_COLORS) == 32
    assert NFL_TEAM_COLORS["KC"] == "#E31837"
    assert NFL_TEAM_COLORS["LA"] == "#003594"
    colors = dashboard_label_colors()
    assert colors["PHI"] == "#004C54"
    assert colors["pass_epa_per_play"] == "#2563EB"


def test_quadrant_uses_saved_play_weighted_metrics():
    params = team_quadrant_params()
    assert params["x"] == "off_epa_per_play"
    assert params["y"] == "def_epa_saved"
    assert params["series"] == "team"
    assert params["adhoc_filters"][0]["comparator"] == "REG"
    heatmap = weekly_heatmap_params()
    assert heatmap["metric"] == "week_net_epa"
    assert heatmap["linear_color_scheme"] == "schemeRdYlGn"
    assert heatmap["groupby"] == "team"


def test_formula_lines_include_show_markers():
    layer = formula_annotation("Even", "0")
    assert layer["showMarkers"] is False
    assert pass_rush_params(defense=False)["annotation_layers"][0]["showMarkers"] is False
    assert model_bar_params()["annotation_layers"][0]["showMarkers"] is False


def test_roster_tables_tint_epa_and_bar_volume():
    offense = roster_table_params(True, False)
    assert "epa_per_carry" in offense["metrics"]
    assert offense["column_config"]["player_rushing_yards"]["showCellBars"] is True
    tinted = {rule["column"] for rule in offense["conditional_formatting"]}
    assert tinted == {"epa_per_dropback", "epa_per_carry", "epa_per_target"}
    defense = roster_table_params(False, True)
    assert defense["column_config"]["tackles"]["showCellBars"] is True
    assert defense["conditional_formatting"] == []


def test_player_bubbles_require_a_season_sample():
    qb = player_bubble_params("qb")
    assert qb["entity"] == "player"
    assert qb["series"] == "current_team_key"
    having = [item["sqlExpression"] for item in qb["adhoc_filters"] if item["clause"] == "HAVING"]
    assert having == ["SUM(dropbacks) >= 100"]
    receivers = player_bubble_params("receiver")
    assert "SUM(targets) >= 35" in receivers["adhoc_filters"][2]["sqlExpression"]
