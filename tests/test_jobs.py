import time
from types import SimpleNamespace

import pytest

from analytics.db import QueryCache
from app.jobs import JobBusyError, _argv, current, start


@pytest.fixture(autouse=True)
def _reset_jobs():
    from app import jobs
    jobs._reset_for_tests()
    yield
    jobs._reset_for_tests()


def test_second_start_raises_busy(monkeypatch):
    def fake_popen(*args, **kwargs):
        proc = SimpleNamespace(pid=1, returncode=None)

        def wait(timeout=None):
            time.sleep(0.2)
            proc.returncode = 0
            return 0

        proc.wait = wait
        proc.poll = lambda: proc.returncode
        return proc

    monkeypatch.setattr("app.jobs.subprocess.Popen", fake_popen)
    start("rebuild")
    with pytest.raises(JobBusyError):
        start("rebuild")
    # let the first job finish
    for _ in range(20):
        if current().status != "running":
            break
        time.sleep(0.05)
    assert current().status in {"succeeded", "failed", "idle"}


def test_nonzero_exit_failed(monkeypatch):
    def fake_popen(*args, **kwargs):
        proc = SimpleNamespace(pid=1, returncode=1)
        proc.wait = lambda timeout=None: 1
        proc.poll = lambda: 1
        return proc

    monkeypatch.setattr("app.jobs.subprocess.Popen", fake_popen)
    start("rebuild")
    for _ in range(20):
        if current().status != "running":
            break
        time.sleep(0.05)
    assert current().status == "failed"


def test_grade_argv_omits_week_when_unset():
    cmd = _argv("grade", 2026, None)
    assert "--season" in cmd and "2026" in cmd
    assert "--week" not in cmd


def test_grade_argv_includes_week_when_set():
    cmd = _argv("grade", 2026, 3)
    assert cmd[-4:] == ["--season", "2026", "--week", "3"]


def test_predict_argv_includes_week_when_set():
    cmd = _argv("predict", 2026, 1)
    assert cmd[-2:] == ["--week", "1"]


def test_update_argv_without_source_refreshes_every_source():
    cmd = _argv("update", None, None)
    assert cmd[-2:] == ["-m", "weekly.update"]
    assert "--odds" not in cmd


def test_update_argv_limits_to_one_source():
    cmd = _argv("update", None, None, source="odds")
    assert cmd[-1] == "--odds"
    cmd = _argv("update", None, None, source="pbp")
    assert cmd[-1] == "--pbp"


def test_update_argv_rejects_unknown_source():
    with pytest.raises(ValueError, match="unknown source"):
        _argv("update", None, None, source="weather")


def test_success_clears_cache(monkeypatch):
    cache = QueryCache()
    cache.set(("points", 2025, None), "cached")

    def fake_popen(*args, **kwargs):
        proc = SimpleNamespace(pid=1, returncode=0)
        proc.wait = lambda timeout=None: 0
        proc.poll = lambda: 0
        return proc

    monkeypatch.setattr("app.jobs.subprocess.Popen", fake_popen)
    start("rebuild", on_success=cache.clear)
    for _ in range(20):
        if current().status != "running":
            break
        time.sleep(0.05)
    assert current().status == "succeeded"
    assert cache.get(("points", 2025, None)) is None
