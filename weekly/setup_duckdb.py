"""Create a local DuckDB database over downloaded nflverse + odds files."""

from __future__ import annotations

import json
import sys

import duckdb

from analytics.dbt_run import BASE_VIEWS, STAT_VIEWS, setup_warehouse
from common import DATA_DIR, DB_PATH, PBP_DIR, ROOT


def connect(read_only: bool = False) -> duckdb.DuckDBPyConnection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(DB_PATH), read_only=read_only)


def setup() -> duckdb.DuckDBPyConnection:
    return setup_warehouse(DB_PATH, DATA_DIR, target="host")


def _view_present(con: duckdb.DuckDBPyConnection, name: str) -> bool:
    row = con.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?",
        [name],
    ).fetchone()
    return bool(row and row[0])


def _count(con: duckdb.DuckDBPyConnection, name: str) -> int | None:
    if not _view_present(con, name):
        return None
    return con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]


def _metric_names() -> list[str]:
    manifest = ROOT / "target" / "semantic_manifest.json"
    if not manifest.exists():
        return []
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    metrics = payload.get("metrics") or payload.get("semantic_manifest", {}).get("metrics") or []
    names: list[str] = []
    for metric in metrics:
        name = metric.get("name") if isinstance(metric, dict) else None
        if name:
            names.append(name)
    return names


def smoke_test(con: duckdb.DuckDBPyConnection) -> None:
    print(f"DuckDB: {DB_PATH}")
    pbp_files = sorted(PBP_DIR.glob("play_by_play_*.parquet"))
    if pbp_files:
        years = [p.stem.split("_")[-1] for p in pbp_files]
        print(f"  pbp: {len(pbp_files)} files on disk ({years[0]}-{years[-1]}, not scanned)")
    else:
        print("  pbp: missing")
    for name in STAT_VIEWS:
        print(f"  {name}: {'ok' if _view_present(con, name) else 'missing'}")
    for name in BASE_VIEWS:
        if name == "pbp":
            continue
        n = _count(con, name)
        if n is None:
            print(f"  {name}: missing")
        else:
            print(f"  {name}: {n:,} rows")

    if _count(con, "schedules"):
        sched = con.execute(
            """
            SELECT MIN(season), MAX(season), COUNT(*)
            FROM schedules
            """
        ).fetchone()
        print(f"schedules seasons: {sched[0]}-{sched[1]} ({sched[2]:,} games)")

    if _count(con, "live_odds"):
        live = con.execute(
            """
            SELECT
                COUNT(DISTINCT COALESCE(game_id, odds_event_id)) AS games,
                COUNT(DISTINCT bookmaker) AS books
            FROM live_odds
            """
        ).fetchone()
        print(f"live odds: {live[0]} games, {live[1]} books")

    names = _metric_names()
    if names:
        print("semantic metrics: " + ", ".join(names[:12]) + ("..." if len(names) > 12 else ""))


def main() -> int:
    con = setup()
    try:
        smoke_test(con)
    finally:
        con.close()
    print("\nReady. Example:")
    print("  import duckdb")
    print(f'  con = duckdb.connect(r"{DB_PATH}")')
    print('  con.sql("SELECT * FROM live_odds LIMIT 10").show()')
    return 0


if __name__ == "__main__":
    sys.exit(main())
