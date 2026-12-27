"""Container warehouse builds must not lock the file Superset is reading."""

from __future__ import annotations

from pathlib import Path

import pytest

from analytics.dbt_run import publish_built_database, run_dbt


def test_container_dbt_uses_the_requested_database_path(monkeypatch, tmp_path: Path) -> None:
    seen: dict[str, str] = {}

    def fake_run(cmd, **kwargs):
        seen["superset"] = kwargs["env"]["SUPERSET_DUCKDB"]
        seen["host"] = kwargs["env"]["NFLVERSE_DUCKDB_PATH"]

        class Result:
            returncode = 0

        return Result()

    monkeypatch.setattr("analytics.dbt_run.subprocess.run", fake_run)
    build = tmp_path / "nflverse.duckdb.building"
    run_dbt(build, tmp_path, target="container", command="parse")
    assert seen["superset"] == str(build)
    assert seen["host"] == str(build)


def test_publish_replaces_the_live_database(tmp_path: Path) -> None:
    live = tmp_path / "nflverse.duckdb"
    build = tmp_path / "nflverse.duckdb.building"
    live.write_bytes(b"old")
    build.write_bytes(b"new")
    publish_built_database(build, live)
    assert live.read_bytes() == b"new"
    assert not build.exists()


def test_publish_refuses_a_leftover_wal(tmp_path: Path) -> None:
    live = tmp_path / "nflverse.duckdb"
    build = tmp_path / "nflverse.duckdb.building"
    live.write_bytes(b"old")
    build.write_bytes(b"new")
    wal = Path(str(build) + ".wal")
    wal.write_bytes(b"pending")
    with pytest.raises(RuntimeError):
        publish_built_database(build, live)
    assert live.read_bytes() == b"old"
