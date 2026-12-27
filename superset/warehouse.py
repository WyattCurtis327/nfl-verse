"""Build the container-local DuckDB catalog over /warehouse parquet."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analytics.dbt_run import publish_built_database, setup_warehouse  # noqa: E402


def main() -> int:
    data_dir = Path(os.environ.get("WAREHOUSE_DIR", "/warehouse"))
    live_path = Path(os.environ.get("SUPERSET_DUCKDB", "/app/superset_home/nflverse.duckdb"))
    build_path = live_path.with_name(live_path.name + ".building")
    for leftover in (build_path, Path(str(build_path) + ".wal")):
        if leftover.exists():
            leftover.unlink()
    # dbt's container profile reads this env var. Point it at the side file
    # before setup_warehouse copies the environment into the dbt process.
    os.environ["SUPERSET_DUCKDB"] = str(build_path)
    con = setup_warehouse(build_path, data_dir, target="container")
    try:
        n = con.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_type = 'VIEW'"
        ).fetchone()
        print(f"warehouse {live_path}: {n[0] if n else 0} views over {data_dir}")
        con.execute("CHECKPOINT")
    finally:
        con.close()
    publish_built_database(build_path, live_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
