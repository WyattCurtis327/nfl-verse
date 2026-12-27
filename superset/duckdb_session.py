"""Session setup for Superset connections to the DuckDB warehouse."""

from __future__ import annotations

# Matches analytics.dbt_run.SEARCH_PATH. A new DuckDB connection starts in main,
# so unqualified sem_* names miss the semantic views unless this is set.
DEFAULT_SEARCH_PATH = "semantic,gold,silver,bronze,main"


def search_path_prequery(schema: str | None) -> str:
    """Return the statement that selects the SQL Lab schema.

    Superset lists DuckDB schemas as catalog.schema, for example
    nflverse.semantic. DuckDB accepts that string as a search_path value.
    search_path cannot be set in connect config; it has to run on the session.
    """
    target = (schema or "").strip() or DEFAULT_SEARCH_PATH
    safe = target.replace("'", "''")
    return f"SET search_path = '{safe}'"
