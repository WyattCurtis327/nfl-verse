import duckdb
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.jobs import JobBusyError
from app.main import create_app, get_con
from tests.warehouse import register_table


@pytest.fixture
def client(mem):
    register_table(
        mem,
        "dim_game",
        pd.DataFrame(
            [
                {
                    "game_id": "2025_01_SF_SEA",
                    "season": 2025,
                    "week": 1,
                    "game_type": "REG",
                    "home_team": "SEA",
                    "away_team": "SF",
                    "home_score": 24,
                    "away_score": 17,
                }
            ]
        ),
    )
    app = create_app()
    app.dependency_overrides[get_con] = lambda: mem
    with TestClient(app) as test_client:
        yield test_client


def test_refresh_page(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "Refresh data" in res.text
    assert "Predict" in res.text
    assert "/api/jobs" in res.text
    assert 'data-source="pbp"' in res.text
    assert 'data-source="schedules"' in res.text
    assert 'data-source="rosters"' in res.text
    assert 'data-source="odds"' in res.text
    assert 'data-source="nfelo"' in res.text


def test_jobs_accept_source(client, monkeypatch):
    seen = {}

    def fake_start(action, season=None, week=None, source=None):
        seen["action"] = action
        seen["source"] = source
        from app.jobs import JobState

        return JobState(status="running", action=action)

    monkeypatch.setattr("app.main.start_job", fake_start)
    res = client.post("/api/jobs", json={"action": "update", "source": "rosters"})
    assert res.status_code == 200
    assert seen == {"action": "update", "source": "rosters"}


def test_meta_ok(client):
    res = client.get("/api/meta")
    assert res.status_code == 200
    body = res.json()
    assert body["stats_season"] == 2025
    assert "views" in body
    assert "job" in body
    assert body["superset_url"] == "http://127.0.0.1:8088"


def test_explore_gone(client):
    res = client.get("/api/explore/points", params={"season": 2025})
    assert res.status_code == 404


def test_jobs_conflict(client, monkeypatch):
    def boom(**kwargs):
        raise JobBusyError("pipeline already running")

    monkeypatch.setattr("app.main.start_job", boom)
    res = client.post("/api/jobs", json={"action": "rebuild"})
    assert res.status_code == 409


def test_meta_warehouse_lock_503(client, monkeypatch):
    def boom(*args, **kwargs):
        raise duckdb.IOException("Could not set lock on file: Conflicting lock is held")

    monkeypatch.setattr("app.main.warehouse_meta", boom)
    res = client.get("/api/meta")
    assert res.status_code == 503
    assert res.json()["reason"] == "pipeline_busy"
