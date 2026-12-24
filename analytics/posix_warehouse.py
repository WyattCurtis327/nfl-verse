"""Rebuild the DuckDB warehouse. View SQL lives in the dbt project."""

from __future__ import annotations

from analytics.dbt_run import (  # noqa: F401
    BASE_VIEWS,
    DASHBOARD_VIEWS,
    setup_warehouse,
)
