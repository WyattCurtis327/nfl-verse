"""SQL Lab must land on the schema chosen in the dropdown."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "superset"))

from duckdb_session import DEFAULT_SEARCH_PATH, search_path_prequery  # noqa: E402


def test_selected_catalog_schema_is_the_search_path():
    assert search_path_prequery("nflverse.semantic") == (
        "SET search_path = 'nflverse.semantic'"
    )


def test_missing_schema_uses_the_warehouse_layers():
    assert search_path_prequery(None) == f"SET search_path = '{DEFAULT_SEARCH_PATH}'"
    assert search_path_prequery("  ") == f"SET search_path = '{DEFAULT_SEARCH_PATH}'"


def test_schema_quotes_are_escaped():
    assert search_path_prequery("o'brien") == "SET search_path = 'o''brien'"
