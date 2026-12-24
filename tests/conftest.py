from __future__ import annotations

import duckdb
import pytest


@pytest.fixture
def mem() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    yield con
    con.close()
