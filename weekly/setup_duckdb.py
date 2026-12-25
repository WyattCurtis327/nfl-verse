"""Create a local DuckDB database over downloaded nflverse + odds files."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from analytics.dbt_run import GOLD_TABLES, SEMANTIC_VIEWS, apply_search_path, setup_warehouse
from common import DB_PATH, LANDING_DIR, PBP_DIR, ROOT


def connect(read_only: bool = False) -> duckdb.DuckDBPyConnection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH), read_only=read_only)
    return apply_search_path(con)


def setup() -> duckdb.DuckDBPyConnection:
    return setup_warehouse(DB_PATH, LANDING_DIR, target="host")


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
        print(f"  pbp parquet: {len(pbp_files)} files on disk ({years[0]}-{years[-1]}, not scanned)")
    else:
        print("  pbp parquet: missing")
    for name in GOLD_TABLES:
        n = _count(con, name)
        if n is None:
            print(f"  {name}: missing")
        else:
            print(f"  {name}: {n:,} rows")
    for name in SEMANTIC_VIEWS:
        n = _count(con, name)
        if n is None:
            print(f"  {name}: missing")
        else:
            print(f"  {name}: {n:,} rows")

    if _count(con, "dim_game"):
        sched = con.execute(
            """
            SELECT MIN(season), MAX(season), COUNT(*)
            FROM dim_game
            """
        ).fetchone()
        print(f"dim_game seasons: {sched[0]}-{sched[1]} ({sched[2]:,} games)")

    if _count(con, "fact_game_line"):
        live = con.execute(
            """
            SELECT
                COUNT(DISTINCT COALESCE(game_id, odds_event_id)) AS games,
                COUNT(DISTINCT bookmaker) AS books
            FROM fact_game_line
            WHERE line_source = 'live' OR line_source IS NULL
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
    print("  con.execute(\"SET search_path = 'semantic,gold,silver_udm,silver_src,main'\")")
    print('  con.sql("SELECT * FROM fact_game_line LIMIT 10").show()')
    return 0


if __name__ == "__main__":
    sys.exit(main())
