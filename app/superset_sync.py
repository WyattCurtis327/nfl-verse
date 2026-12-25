"""Tell the Superset container to rebuild POSIX views and drop chart cache."""

from __future__ import annotations

import logging
import shutil
import subprocess

from common import ROOT

log = logging.getLogger(__name__)

COMPOSE_FILE = ROOT / "superset" / "docker-compose.yml"


def refresh_container_warehouse() -> None:
    docker = shutil.which("docker")
    if docker is None or not COMPOSE_FILE.exists():
        return
    compose = [docker, "compose", "-f", str(COMPOSE_FILE)]
    commands = (
        [*compose, "exec", "-T", "superset", "python", "/app/pythonpath/warehouse.py"],
        [*compose, "exec", "-T", "redis", "redis-cli", "FLUSHDB"],
    )
    for cmd in commands:
        try:
            subprocess.run(cmd, check=False, timeout=300, capture_output=True, text=True)
        except (OSError, subprocess.TimeoutExpired) as exc:
            log.info("superset sync skipped: %s", exc)
            return
