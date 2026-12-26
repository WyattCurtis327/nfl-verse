from __future__ import annotations

import json
import subprocess
import sys
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Callable

from common import JOB_DIR, ROOT

STATUS_PATH = JOB_DIR / "current.json"
LOG_PATH = JOB_DIR / "current.log"

ACTIONS = {
    "update": "weekly.update",
    "predict": "weekly.predict",
    "grade": "weekly.grade",
    "rebuild": "weekly.setup_duckdb",
}

UPDATE_SOURCES = {
    "pbp": "--pbp",
    "schedules": "--schedules",
    "rosters": "--rosters",
    "odds": "--odds",
    "nfelo": "--nfelo",
}


class JobBusyError(RuntimeError):
    pass


@dataclass
class JobState:
    status: str = "idle"
    action: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    log_tail: str = ""
    argv: list[str] | None = None


_lock = threading.Lock()
_state = JobState()
_thread: threading.Thread | None = None


def current() -> JobState:
    with _lock:
        log = LOG_PATH.read_text(encoding="utf-8", errors="replace")[-4000:] if LOG_PATH.exists() else _state.log_tail
        return JobState(
            status=_state.status,
            action=_state.action,
            started_at=_state.started_at,
            finished_at=_state.finished_at,
            log_tail=log,
            argv=list(_state.argv) if _state.argv else None,
        )


def is_rebuild_running() -> bool:
    st = current()
    return st.status == "running" and st.action == "rebuild"


def _persist(state: JobState) -> None:
    JOB_DIR.mkdir(parents=True, exist_ok=True)
    STATUS_PATH.write_text(json.dumps(asdict(state), indent=2), encoding="utf-8")


def _argv(
    action: str,
    season: int | None,
    week: int | None,
    source: str | None = None,
) -> list[str]:
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action}")
    cmd = [sys.executable, "-m", ACTIONS[action]]
    if action == "update" and source:
        flag = UPDATE_SOURCES.get(source)
        if flag is None:
            raise ValueError(f"unknown source {source}")
        cmd.append(flag)
    if action == "predict" and week is not None:
        cmd.extend(["--week", str(week)])
    if action == "grade":
        if season is None:
            raise ValueError("grade requires season")
        cmd.extend(["--season", str(season)])
        if week is not None:
            cmd.extend(["--week", str(week)])
    return cmd


def start(
    action: str,
    *,
    season: int | None = None,
    week: int | None = None,
    source: str | None = None,
    on_success: Callable[[], None] | None = None,
) -> JobState:
    global _thread
    argv = _argv(action, season, week, source=source)
    with _lock:
        if _state.status == "running":
            raise JobBusyError("pipeline already running")
        JOB_DIR.mkdir(parents=True, exist_ok=True)
        LOG_PATH.write_text("", encoding="utf-8")
        now = datetime.now(timezone.utc).isoformat()
        _state.status = "running"
        _state.action = action
        _state.started_at = now
        _state.finished_at = None
        _state.log_tail = ""
        _state.argv = argv
        _persist(_state)

    def _run() -> None:
        log_handle = LOG_PATH.open("w", encoding="utf-8")
        try:
            proc = subprocess.Popen(
                argv,
                cwd=str(ROOT),
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                text=True,
            )
            code = proc.wait()
        finally:
            log_handle.close()
        with _lock:
            _state.finished_at = datetime.now(timezone.utc).isoformat()
            _state.status = "succeeded" if code == 0 else "failed"
            _state.log_tail = LOG_PATH.read_text(encoding="utf-8", errors="replace")[-4000:]
            _persist(_state)
        if code == 0 and on_success is not None:
            on_success()

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    _thread = thread
    return current()


def _reset_for_tests() -> None:
    global _state, _thread
    thread = _thread
    if thread is not None and thread.is_alive():
        thread.join(timeout=5)
    with _lock:
        _state = JobState()
        _thread = None
