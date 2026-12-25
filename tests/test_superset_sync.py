from app.superset_sync import refresh_container_warehouse


def test_refresh_skips_when_docker_missing(monkeypatch):
    monkeypatch.setattr("app.superset_sync.shutil.which", lambda name: None)
    refresh_container_warehouse()
