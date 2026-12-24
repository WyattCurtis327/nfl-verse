from __future__ import annotations

import re
import threading
from typing import Any

import duckdb
import pandas as pd

from analytics.db import rows_payload

ALLOWED = {"select", "with", "describe", "show"}
DEFAULT_TIMEOUT_S = 15
DEFAULT_MAX_ROWS = 5000


class SqlSandboxError(ValueError):
    pass


def _first_keyword(sql: str) -> str:
    stripped = sql.strip()
    stripped = re.sub(r"/\*.*?\*/", " ", stripped, flags=re.S)
    lines = []
    for line in stripped.splitlines():
        if "--" in line:
            line = line[: line.index("--")]
        lines.append(line)
    stripped = " ".join(lines).strip()
    match = re.match(r"([A-Za-z]+)", stripped)
    if not match:
        raise SqlSandboxError("empty query")
    return match.group(1).lower()


def assert_allowed(sql: str) -> str:
    stripped = sql.strip()
    if not stripped:
        raise SqlSandboxError("empty query")
    body = stripped.rstrip(";").strip()
    if ";" in body:
        raise SqlSandboxError("multiple statements are not allowed")
    keyword = _first_keyword(body)
    if keyword not in ALLOWED:
        raise SqlSandboxError(f"{keyword.upper()} is not allowed")
    return body


def _short_message(exc: BaseException) -> str:
    text = str(exc).strip() or "query failed"
    return text.splitlines()[0].strip()[:240]


def _execute(con: duckdb.DuckDBPyConnection, sql: str, timeout_s: int) -> pd.DataFrame:
    box: dict[str, Any] = {}

    def worker() -> None:
        try:
            box["frame"] = con.sql(sql).df()
        except Exception as exc:  # noqa: BLE001 - re-raised on the caller thread
            box["error"] = exc

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join(timeout=timeout_s)
    if thread.is_alive():
        try:
            con.interrupt()
        except Exception:
            pass
        thread.join(timeout=max(timeout_s, 1))
        raise SqlSandboxError("query timed out")
    error = box.get("error")
    if error is not None:
        if "interrupt" in str(error).lower():
            raise SqlSandboxError("query timed out") from error
        raise error
    return box["frame"]


def run_sql(
    con: duckdb.DuckDBPyConnection,
    query: str,
    *,
    max_rows: int = DEFAULT_MAX_ROWS,
    timeout_s: int = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    sql = assert_allowed(query)
    keyword = _first_keyword(sql)
    if keyword in {"select", "with"}:
        sql = f"SELECT * FROM ( {sql} ) AS _sandbox LIMIT {max_rows + 1}"
    try:
        frame = _execute(con, sql, timeout_s)
    except duckdb.Error as exc:
        text = str(exc).lower()
        if "lock" in text or "conflict" in text:
            raise
        raise SqlSandboxError(_short_message(exc)) from exc
    truncated = len(frame) == max_rows + 1
    if truncated:
        frame = frame.iloc[:max_rows]
    columns = list(frame.columns)
    return {"columns": columns, "rows": rows_payload(frame), "truncated": bool(truncated)}
