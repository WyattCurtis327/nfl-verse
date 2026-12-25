"""Build the container-local DuckDB catalog over /warehouse parquet."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analytics.dbt_run import setup_warehouse  # noqa: E402


def main() -> int:
    data_dir = Path(os.environ.get("WAREHOUSE_DIR", "/warehouse"))
    db_path = Path(os.environ.get("SUPERSET_DUCKDB", "/app/superset_home/nflverse.duckdb"))
    con = setup_warehouse(db_path, data_dir, target="container")
    try:
        n = con.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_type = 'VIEW'"
        ).fetchone()
        print(f"warehouse {db_path}: {n[0] if n else 0} views over {data_dir}")
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
