import pandas as pd
import pytest

from analytics.sql_sandbox import SqlSandboxError, run_sql
from tests.warehouse import register_table


def test_select_allowed(mem):
    register_table(mem, "schedules", pd.DataFrame([{"season": 2025, "team": "SEA"}]))
    result = run_sql(mem, "SELECT season, team FROM schedules")
    assert result["columns"] == ["season", "team"]
    assert result["rows"] == [{"season": 2025, "team": "SEA"}]
    assert result["truncated"] is False


def test_with_allowed(mem):
    register_table(mem, "schedules", pd.DataFrame([{"season": 2025}]))
    result = run_sql(mem, "WITH x AS (SELECT season FROM schedules) SELECT * FROM x")
    assert result["rows"][0]["season"] == 2025


def test_insert_rejected(mem):
    with pytest.raises(SqlSandboxError, match="not allowed"):
        run_sql(mem, "INSERT INTO schedules VALUES (1)")


def test_copy_rejected(mem):
    with pytest.raises(SqlSandboxError, match="not allowed"):
        run_sql(mem, "COPY schedules TO 'out.parquet'")


def test_multiple_statements_rejected(mem):
    with pytest.raises(SqlSandboxError, match="multiple"):
        run_sql(mem, "SELECT 1; SELECT 2")


def test_row_cap_truncated(mem):
    register_table(mem, "schedules", pd.DataFrame({"season": list(range(10))}))
    result = run_sql(mem, "SELECT season FROM schedules", max_rows=3)
    assert len(result["rows"]) == 3
    assert result["truncated"] is True


def test_row_cap_not_truncated_at_limit(mem):
    register_table(mem, "schedules", pd.DataFrame({"season": list(range(3))}))
    result = run_sql(mem, "SELECT season FROM schedules", max_rows=3)
    assert len(result["rows"]) == 3
    assert result["truncated"] is False


def test_with_row_cap_truncated(mem):
    register_table(mem, "schedules", pd.DataFrame({"season": list(range(8))}))
    result = run_sql(mem, "WITH x AS (SELECT season FROM schedules) SELECT * FROM x", max_rows=2)
    assert len(result["rows"]) == 2
    assert result["truncated"] is True


def test_describe_allowed(mem):
    register_table(mem, "schedules", pd.DataFrame([{"season": 2025, "team": "SEA"}]))
    result = run_sql(mem, "DESCRIBE schedules")
    assert result["truncated"] is False
    assert any(c.lower() in {"column_name", "name"} for c in result["columns"])


def test_show_allowed(mem):
    register_table(mem, "schedules", pd.DataFrame([{"season": 2025}]))
    result = run_sql(mem, "SHOW TABLES")
    assert result["truncated"] is False
    names = [str(v) for row in result["rows"] for v in row.values()]
    assert any("schedules" in n for n in names)


def test_execution_error_is_sandbox_error(mem):
    with pytest.raises(SqlSandboxError, match="no_such_table|does not exist|Catalog"):
        run_sql(mem, "SELECT * FROM no_such_table")


def test_timeout_still_runs_simple_select(mem):
    result = run_sql(mem, "SELECT 1 AS x", timeout_s=2)
    assert result["rows"] == [{"x": 1}]
    assert result["truncated"] is False
