# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Run fingerprints: enough context to reproduce or audit any result.

A fingerprint answers "which code, on which interpreter, with which libraries
produced this?". It is attached to runs, datasets and exports from Phase 2 on.
"""

from __future__ import annotations

import importlib.metadata
import platform
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

import mythlab
from mythlab.provenance.ownership import ownership_block

_TRACKED_PACKAGES = (
    "chess",
    "fastapi",
    "pydantic",
    "sqlalchemy",
    "alembic",
    "psutil",
    "polars",
    "zstandard",
)
_REPO_ROOT = Path(__file__).resolve().parents[3]


def _git(*args: str) -> str | None:
    git = shutil.which("git")
    if git is None:
        return None
    try:
        result = subprocess.run(  # noqa: S603 - fixed arguments, no shell
            [git, "-C", str(_REPO_ROOT), *args],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


@cache
def code_version() -> dict[str, Any]:
    """Describe the code that is running.

    Returns the Git commit and whether the working tree has uncommitted
    changes ("dirty"). Outside a Git checkout it falls back to the package
    version only, and says so instead of guessing.
    """
    commit = _git("rev-parse", "HEAD")
    if commit is None:
        return {"package_version": mythlab.__version__, "git_commit": None, "dirty": None}
    status = _git("status", "--porcelain")
    return {
        "package_version": mythlab.__version__,
        "git_commit": commit,
        "dirty": bool(status),
    }


def _package_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in _TRACKED_PACKAGES:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def run_fingerprint(extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a JSON-serialisable fingerprint for a run, dataset or export."""
    fingerprint: dict[str, Any] = {
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "code": code_version(),
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
        "packages": _package_versions(),
        "ownership": ownership_block(),
    }
    if extra:
        fingerprint["extra"] = extra
    return fingerprint
