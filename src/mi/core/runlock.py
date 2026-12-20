"""Run lock for cron-started commands: stops two runs from overlapping.

Cron starts a job on time whether or not the previous run has finished. A lock file in var/ makes the
second start exit immediately (exit code 3) instead of running twice on the same data.
A lock older than `runtime.lock_max_age_hours` is treated as left behind by a crashed run and replaced.
"""

from __future__ import annotations

import os
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from mi.core.config import PROJECT_ROOT

VAR_DIR = PROJECT_ROOT / "var"
EXIT_LOCKED = 3


class RunLockedError(RuntimeError):
    pass


@contextmanager
def run_lock(name: str, var_dir: Path | None = None, max_age_hours: float = 12) -> Iterator[None]:
    var_dir = var_dir or VAR_DIR
    var_dir.mkdir(parents=True, exist_ok=True)
    lock = var_dir / f"{name}.lock"
    if lock.exists() and time.time() - lock.stat().st_mtime > max_age_hours * 3600:
        lock.unlink(missing_ok=True)
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise RunLockedError(f"'{name}' is already running (lock file {lock})") from exc
    try:
        os.write(fd, f"pid={os.getpid()} started={datetime.now().astimezone().isoformat(timespec='seconds')}".encode())
        os.close(fd)
        yield
    finally:
        lock.unlink(missing_ok=True)
