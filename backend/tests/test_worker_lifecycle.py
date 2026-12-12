# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Worker lifetime: the background worker never outlives the server that started it.

The process tests start a real ``mythlab serve --worker`` and stop it the two
ways it is stopped in practice: SIGTERM (a normal shutdown request) and
SIGKILL (no chance to clean up at all).
"""

from __future__ import annotations

import contextlib
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import psutil
import pytest

import mythlab.jobs.worker as worker_module
from mythlab.config import Settings
from mythlab.jobs.worker import StopSignal, watch_parent, worker_status

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")


def test_watch_parent_stops_when_the_parent_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker_module, "PARENT_CHECK_SECONDS", 0.05)
    messages: list[str] = []
    stop = StopSignal()
    watch_parent(os.getppid() + 100_000, stop, messages.append).join(timeout=5)
    assert stop.is_set()
    assert "API server" in (stop.reason or "")
    assert messages


def test_watch_parent_keeps_running_while_the_parent_lives(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker_module, "PARENT_CHECK_SECONDS", 0.05)
    stop = StopSignal()
    thread = watch_parent(os.getppid(), stop, lambda _msg: None)
    time.sleep(0.3)
    assert not stop.is_set()
    stop.set("test finished")
    thread.join(timeout=5)
    assert not thread.is_alive()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _start_server(settings: Settings) -> tuple[subprocess.Popen[bytes], int]:
    log_path = settings.db_path.parent.parent / "server.log"
    env = {
        **os.environ,
        "CHESSMYTHLAB_DATA_DIR": str(settings.data_dir),
        "CHESSMYTHLAB_DB_PATH": str(settings.db_path),
        "CHESSMYTHLAB_SCRATCH_DIR": str(settings.scratch_dir),
        "CHESSMYTHLAB_FRONTEND_DIST": str(settings.frontend_dist),
        "CHESSMYTHLAB_MIN_INTERNAL_FREE_GB": "0.5",
        "CHESSMYTHLAB_WARN_INTERNAL_FREE_GB": "0.5",
    }
    server = subprocess.Popen(
        [sys.executable, "-m", "mythlab.cli", "serve", "--worker", "--port", str(_free_port())],
        env=env,
        cwd=Path(__file__).resolve().parents[1],
        stdout=log_path.open("wb"),
        stderr=subprocess.STDOUT,
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        status = worker_status(settings)
        if status["alive"]:
            return server, int(status["pid"])
        if server.poll() is not None:
            break
        time.sleep(0.2)
    server.kill()
    pytest.fail(f"the worker did not start:\n{log_path.read_text(errors='replace')[-3000:]}")


def _gone(pid: int, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if psutil.Process(pid).status() == psutil.STATUS_ZOMBIE:
                return True
        except psutil.NoSuchProcess:
            return True
        time.sleep(0.1)
    return False


@posix_only
@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGKILL], ids=["sigterm", "sigkill"])
def test_worker_exits_with_the_server(settings: Settings, sig: signal.Signals) -> None:
    server, worker_pid = _start_server(settings)
    try:
        server.send_signal(sig)
        server.wait(timeout=30)
        assert _gone(worker_pid, timeout=15), "the worker outlived the server"
        assert not worker_status(settings)["alive"]
    finally:
        for pid in (server.pid, worker_pid):
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)


def test_concurrent_first_start_migrations_do_not_collide(settings: Settings) -> None:
    """Several processes migrating one fresh database at once must all succeed.

    Each process imports first, then waits for a shared start file, so the
    migrations really overlap instead of being spread out by import time.
    """
    go = settings.db_path.parent.parent / "go"
    script = (
        "import sys, time; from pathlib import Path; from mythlab.config import Settings; "
        "from mythlab.database import upgrade_database; "
        "s = Settings(_env_file=None, data_dir=Path(sys.argv[1]), db_path=Path(sys.argv[2]), "
        "min_internal_free_gb=0.5, warn_internal_free_gb=0.5); "
        "[time.sleep(0.005) for _ in iter(lambda: Path(sys.argv[3]).exists(), True)]; "
        "upgrade_database(s)"
    )
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", script, str(settings.data_dir), str(settings.db_path), str(go)],
            cwd=Path(__file__).resolve().parents[1],
            stderr=subprocess.PIPE,
        )
        for _ in range(6)
    ]
    time.sleep(4)  # let every process finish importing
    go.touch()
    errors = [p.communicate(timeout=120)[1].decode() for p in procs]
    assert [p.returncode for p in procs] == [0] * len(procs), "\n".join(errors)[-3000:]
