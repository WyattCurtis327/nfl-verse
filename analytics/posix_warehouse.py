"""Rebuild the DuckDB warehouse. View SQL lives in the dbt project."""

from __future__ import annotations

from analytics.dbt_run import GOLD_TABLES, setup_warehouse  # noqa: F401
