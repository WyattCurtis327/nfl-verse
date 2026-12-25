from pathlib import Path

import duckdb

from analytics.dbt_run import apply_search_path, run_dbt
from tests.test_semantic_views import _pbp, _rosters, _schedules
from tests.warehouse import write_parquet

REQUIRED_META = (
    "meta_source_system_code",
    "meta_source_table",
    "meta_load_ts",
)

LAYER_PREDICATE = """
    (table_schema = 'silver_src' AND table_name LIKE 'slv_%')
    OR (table_schema = 'silver_udm' AND (table_name LIKE '%_hb' OR table_name LIKE '%_sp'))
    OR (table_schema = 'gold' AND (table_name LIKE 'dim_%' OR table_name LIKE 'fact_%'))
    OR (table_schema = 'semantic' AND table_name LIKE 'sem_%')
"""


def test_every_sudm_model_has_row_metadata_dates(tmp_path: Path) -> None:
    write_parquet(tmp_path / "pbp" / "play_by_play_2025.parquet", _pbp())
    write_parquet(tmp_path / "schedules" / "games.parquet", _schedules())
    write_parquet(tmp_path / "rosters" / "roster_2025.parquet", _rosters())
    db_path = tmp_path / "warehouse.duckdb"
    run_dbt(
        db_path,
        tmp_path,
        select="path:models path:seeds path:dbt_tests",
    )
    con = apply_search_path(duckdb.connect(str(db_path)))
    try:
        relations = con.execute(
            f"""
            SELECT table_schema, table_name
            FROM information_schema.tables
            WHERE {LAYER_PREDICATE}
            ORDER BY 1, 2
            """
        ).fetchall()
        assert relations, "expected SUDM model relations in the warehouse"

        missing: list[str] = []
        null_dates: list[str] = []
        for schema, name in relations:
            columns = {
                row[0].lower()
                for row in con.execute(
                    """
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = ? AND table_name = ?
                    """,
                    [schema, name],
                ).fetchall()
            }
            for column in REQUIRED_META:
                if column not in columns:
                    missing.append(f"{schema}.{name}.{column}")
            if "meta_load_ts" in columns:
                n_null = con.execute(
                    f'SELECT COUNT(*) FROM "{schema}"."{name}" WHERE meta_load_ts IS NULL'
                ).fetchone()[0]
                if n_null:
                    null_dates.append(f"{schema}.{name} has {n_null} null meta_load_ts")

        assert missing == []
        assert null_dates == []
    finally:
        con.close()
