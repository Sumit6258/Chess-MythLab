# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Hardware and environment diagnostics (``mythlab diagnose``).

Design rules:
* Must run with only the Phase 1 dependencies installed. PyTorch and Stockfish
  are optional; their absence is reported as a fact, never raised as an error.
* Read-only. Diagnostics never create, move or delete files.
* Every recommendation in the verdict is tied to a measured value.
"""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import psutil

from mythlab.config import Settings
from mythlab.storage.datadir import DataDirState, inspect_data_dir
from mythlab.storage.guard import GB, internal_free_bytes

MIN_PYTHON = (3, 12)
LOW_AVAILABLE_RAM_GB = 2.0


class Level(StrEnum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass(frozen=True, slots=True)
class Finding:
    level: Level
    message: str


@dataclass(slots=True)
class DiagnosticsReport:
    sections: dict[str, dict[str, Any]]
    findings: list[Finding] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.sections,
            "verdict": [{"level": f.level.value, "message": f.message} for f in self.findings],
        }


# ------------------------------------------------------------------ probes


def _run(cmd: list[str], timeout: float = 3.0) -> str | None:
    try:
        out = subprocess.run(  # noqa: S603 - fixed argument lists, no shell
            cmd, capture_output=True, text=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def _sysctl(name: str) -> str | None:
    exe = shutil.which("sysctl") or "/usr/sbin/sysctl"
    return _run([exe, "-n", name])


def cpu_model() -> str:
    system = platform.system()
    if system == "Darwin":
        model = _sysctl("machdep.cpu.brand_string")
        if model:
            return model
    if system == "Linux":
        try:
            for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return platform.processor() or "unknown"


def running_under_rosetta() -> bool | None:
    """True when an x86_64 Python runs translated on Apple Silicon.

    That combination works but is markedly slower for number crunching, and
    native arm64 wheels (PyTorch, NumPy) will not be used.
    """
    if platform.system() != "Darwin":
        return None
    value = _sysctl("sysctl.proc_translated")
    if value is None:
        return False  # the key is absent on Intel Macs
    return value.strip() == "1"


def os_description() -> dict[str, Any]:
    system = platform.system()
    version = platform.mac_ver()[0] if system == "Darwin" else platform.release()
    return {
        "name": "macOS" if system == "Darwin" else system,
        "version": version,
        "architecture": platform.machine(),
        "rosetta_translated": running_under_rosetta(),
    }


def directory_size(path: Path) -> int | None:
    """On-disk size of a folder tree, without following symlinks."""
    if not path.exists():
        return None
    total = 0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        stat = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    blocks = getattr(stat, "st_blocks", None)
                    total += blocks * 512 if blocks is not None else stat.st_size
                    if entry.is_dir(follow_symlinks=False):
                        stack.append(Path(entry.path))
        except OSError:
            continue
    return total


def _venv_path(settings: Settings) -> Path | None:
    if sys.prefix != sys.base_prefix:
        return Path(sys.prefix)
    candidate = settings.repo_root / "backend" / ".venv"
    return candidate if candidate.exists() else None


def torch_info() -> dict[str, Any]:
    if importlib.util.find_spec("torch") is None:
        return {"installed": False}
    import torch  # noqa: PLC0415 - deliberately lazy: torch is heavy and optional

    mps_backend = getattr(torch.backends, "mps", None)
    return {
        "installed": True,
        "version": str(torch.__version__),
        "cuda_available": bool(torch.cuda.is_available()),
        "mps_available": bool(mps_backend.is_available()) if mps_backend else False,
        "intraop_threads": int(torch.get_num_threads()),
    }


def registered_engines(settings: Settings) -> list[str]:
    """Names of active registered engines, read without creating or migrating the database."""
    if not settings.db_path.is_file():
        return []
    try:
        uri = f"file:{settings.db_path}?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=2)) as conn:
            rows = conn.execute(
                "SELECT display_name FROM engines WHERE status = 'active'"
            ).fetchall()
    except sqlite3.Error:
        return []
    return [str(r[0]) for r in rows]


def stockfish_info(settings: Settings) -> dict[str, Any]:
    info: dict[str, Any] = {
        "configured_path": str(settings.stockfish_path) if settings.stockfish_path else None,
        "threads": settings.engine_threads,
        "hash_mb": settings.engine_hash_mb,
        "starts": False,
        "id_name": None,
        "registered": registered_engines(settings),
    }
    path = settings.stockfish_path
    if path is None or not path.is_file():
        return info
    try:
        proc = subprocess.run(  # noqa: S603 - user-configured engine binary, no shell
            [str(path)],
            input="uci\nquit\n",
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return info
    for line in proc.stdout.splitlines():
        if line.startswith("id name "):
            info["id_name"] = line.removeprefix("id name ").strip()
        if line.strip() == "uciok":
            info["starts"] = True
    return info


def syzygy_info(settings: Settings) -> dict[str, Any]:
    path = settings.syzygy_path
    if path is None:
        return {"configured_path": None, "wdl_tables": 0, "dtz_tables": 0}
    if not path.is_dir():
        return {"configured_path": str(path), "available": False, "wdl_tables": 0, "dtz_tables": 0}
    return {
        "configured_path": str(path),
        "available": True,
        "wdl_tables": sum(1 for _ in path.glob("*.rtbw")),
        "dtz_tables": sum(1 for _ in path.glob("*.rtbz")),
    }


# ------------------------------------------------------------------ report


def build_report(settings: Settings, *, include_sizes: bool = True) -> DiagnosticsReport:
    vm = psutil.virtual_memory()
    internal_usage = shutil.disk_usage(settings.repo_root)
    data_status = inspect_data_dir(settings)
    venv = _venv_path(settings)

    sections: dict[str, dict[str, Any]] = {
        "system": os_description(),
        "python": {
            "version": platform.python_version(),
            "implementation": platform.python_implementation(),
            "executable": sys.executable,
            "virtualenv_active": sys.prefix != sys.base_prefix,
        },
        "cpu": {
            "model": cpu_model(),
            "logical_cores": os.cpu_count(),
            "physical_cores": psutil.cpu_count(logical=False),
        },
        "memory": {"total_bytes": vm.total, "available_bytes": vm.available},
        "internal_storage": {
            "path": str(settings.repo_root),
            "free_bytes": internal_usage.free,
            "total_bytes": internal_usage.total,
            "database_disk_free_bytes": internal_free_bytes(settings),
        },
        "data_dir": data_status.to_dict(),
        "pytorch": torch_info(),
        "stockfish": stockfish_info(settings),
        "syzygy": syzygy_info(settings),
    }
    if include_sizes:
        db = settings.db_path
        db_bytes = sum(
            p.stat().st_size
            for p in (db, db.with_name(db.name + "-wal"), db.with_name(db.name + "-shm"))
            if p.exists()
        )
        sections["sizes"] = {
            "venv_path": str(venv) if venv else None,
            "venv_bytes": directory_size(venv) if venv else None,
            "node_modules_bytes": directory_size(settings.repo_root / "frontend" / "node_modules"),
            "database_bytes": db_bytes if db.exists() else None,
            "scratch_bytes": directory_size(settings.scratch_dir),
        }

    report = DiagnosticsReport(sections=sections)
    report.findings.extend(_verdict(settings, sections, data_status.state))
    return report


def _verdict(
    settings: Settings, s: dict[str, dict[str, Any]], data_state: DataDirState
) -> list[Finding]:
    findings: list[Finding] = []
    if sys.version_info < MIN_PYTHON:
        findings.append(
            Finding(
                Level.ERROR, f"Python {platform.python_version()} is too old; 3.12+ is required."
            )
        )

    free_gb = s["internal_storage"]["database_disk_free_bytes"] / GB
    if free_gb < settings.min_internal_free_gb:
        findings.append(
            Finding(
                Level.ERROR,
                f"Internal free space is {free_gb:.1f} GB, below the {settings.min_internal_free_gb:.1f} GB "
                "safety reserve. Writes to internal storage will be refused.",
            )
        )
    elif free_gb < settings.warn_internal_free_gb:
        findings.append(
            Finding(
                Level.WARNING,
                f"Internal free space is {free_gb:.1f} GB. Keep at least "
                f"{settings.warn_internal_free_gb:.1f} GB free for the OS, swap and installs.",
            )
        )

    if data_state is not DataDirState.READY:
        findings.append(Finding(Level.WARNING, f"Data directory: {s['data_dir']['message']}"))
    elif s["data_dir"]["same_device_as_repo"]:
        findings.append(
            Finding(
                Level.WARNING,
                "The data directory is on the same disk as the repository; bulk data belongs on the external drive.",
            )
        )

    available_gb = s["memory"]["available_bytes"] / GB
    if available_gb < LOW_AVAILABLE_RAM_GB:
        findings.append(
            Finding(
                Level.WARNING,
                f"Only {available_gb:.1f} GB RAM available. Close other apps before engine or training jobs.",
            )
        )

    if s["system"].get("rosetta_translated"):
        findings.append(
            Finding(
                Level.WARNING,
                "Python is an x86_64 build running under Rosetta on Apple Silicon. Install a native "
                "arm64 Python and recreate the virtual environment for much better performance.",
            )
        )

    if not s["pytorch"]["installed"]:
        findings.append(Finding(Level.INFO, "PyTorch is not installed (needed from Phase 7)."))
    if not s["stockfish"]["registered"]:
        findings.append(
            Finding(
                Level.INFO,
                "No engine is registered, so engine features are off. Install Stockfish, then run "
                "'mythlab engine detect' and 'mythlab engine register PATH'.",
            )
        )
    return findings


# ------------------------------------------------------------------ text rendering


def _gb(value: int | None) -> str:
    return "n/a" if value is None else f"{value / GB:.2f} GB"


def render_text(report: DiagnosticsReport) -> str:
    s = report.sections
    sysinfo, py, cpu, mem = s["system"], s["python"], s["cpu"], s["memory"]
    internal, data = s["internal_storage"], s["data_dir"]
    lines = [
        "Chess MythLab diagnostics",
        f"  System     : {sysinfo['name']} {sysinfo['version']} ({sysinfo['architecture']})"
        + ("  [Rosetta]" if sysinfo.get("rosetta_translated") else ""),
        f"  Python     : {py['version']}  venv: {'yes' if py['virtualenv_active'] else 'no'}",
        f"  CPU        : {cpu['model']}  logical: {cpu['logical_cores']}  physical: {cpu['physical_cores']}",
        f"  RAM        : {_gb(mem['available_bytes'])} available of {_gb(mem['total_bytes'])}",
        f"  Internal   : {_gb(internal['free_bytes'])} free of {_gb(internal['total_bytes'])}",
        f"  Data dir   : {data['path'] or 'not set'}  state: {data['state']}"
        + (f"  free: {_gb(data['free_bytes'])}" if data["free_bytes"] is not None else "")
        + (
            f"  separate disk: {'no' if data['same_device_as_repo'] else 'yes'}"
            if data["same_device_as_repo"] is not None
            else ""
        ),
    ]
    if "sizes" in s:
        z = s["sizes"]
        lines.append(
            f"  Sizes      : venv {_gb(z['venv_bytes'])}  node_modules {_gb(z['node_modules_bytes'])}"
            f"  database {_gb(z['database_bytes'])}  scratch {_gb(z['scratch_bytes'])}"
        )
    torch = s["pytorch"]
    lines.append(
        f"  PyTorch    : {torch['version']}  CUDA: {torch['cuda_available']}  threads: {torch['intraop_threads']}"
        if torch["installed"]
        else "  PyTorch    : not installed"
    )
    sf = s["stockfish"]
    lines.append(
        f"  Stockfish  : {sf['id_name']}  Threads={sf['threads']}  Hash={sf['hash_mb']} MB"
        if sf["starts"]
        else f"  Stockfish  : {'not configured' if not sf['configured_path'] else 'did not start'}"
        f"  (defaults Threads={sf['threads']}, Hash={sf['hash_mb']} MB)"
    )
    lines.append(f"  Engines    : {', '.join(sf['registered']) or 'none registered'}")
    counts = {lvl: sum(1 for f in report.findings if f.level is lvl) for lvl in Level}
    lines.append(
        f"  Verdict    : {counts[Level.ERROR]} error(s), {counts[Level.WARNING]} warning(s), "
        f"{counts[Level.INFO]} note(s)"
    )
    lines.extend(f"    [{f.level.value}] {f.message}" for f in report.findings)
    return "\n".join(lines)
