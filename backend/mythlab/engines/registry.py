# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Registered engines.

An engine is registered by path. Registration starts the program once, reads
its UCI identity and options, hashes the binary and creates a default profile.
Nothing is ever downloaded; detection only looks at paths that already exist.

Before every use the binary is checked again. A cheap check (size and
modification time) runs first; the SHA-256 is recomputed only when those
differ. A changed binary is refused, because results produced by a different
program must not be attributed to the registered one.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from mythlab.config import Settings
from mythlab.database import EngineCheckRecord, EngineProfileRecord, EngineRecord
from mythlab.engines.slot import engine_slot
from mythlab.engines.uci import EngineStartError, probe
from mythlab.jobs.queue import aware, new_id, now

COMMON_PATHS = (
    "/opt/homebrew/bin/stockfish",  # Homebrew on Apple silicon
    "/usr/local/bin/stockfish",  # Homebrew on Intel Macs, manual installs
    "/usr/games/stockfish",  # Debian and Ubuntu package
    "/usr/bin/stockfish",
)


def iso(value: datetime | None) -> str | None:
    """Timestamps leave the API as timezone-aware ISO strings (SQLite stores them naive, in UTC)."""
    stamped = aware(value)
    return stamped.isoformat() if stamped else None


class EngineRegistryError(ValueError):
    """A registration or lookup problem, explained in plain words."""


class EngineNotFoundError(EngineRegistryError):
    """No engine has the given ID."""


class EngineBinaryChangedError(RuntimeError):
    """The file at the registered path is no longer the registered binary."""


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def check_executable(path: Path) -> Path:
    """Resolve and validate a path given by the user."""
    path = path.expanduser()
    if not path.exists():
        raise EngineRegistryError(f"No file exists at {path}.")
    if path.is_dir():
        raise EngineRegistryError(
            f"{path} is a folder. Give the path of the engine program itself."
        )
    if not os.access(path, os.X_OK):
        raise EngineRegistryError(
            f"{path} is not marked as executable, so it cannot be an engine program as it stands. "
            "If it is a downloaded engine program, make it executable (chmod +x) and allow it under "
            "System Settings, Privacy and Security, if macOS blocks it."
        )
    return path.resolve()


def candidates(settings: Settings) -> list[dict[str, Any]]:
    """Existing engine programs worth offering for registration. Nothing is started."""
    seen: set[Path] = set()
    found: list[dict[str, Any]] = []
    sources: list[tuple[str, str | None]] = [
        (
            "CHESSMYTHLAB_STOCKFISH_PATH",
            str(settings.stockfish_path) if settings.stockfish_path else None,
        ),
        ("PATH", shutil.which("stockfish")),
        *(("common location", p) for p in COMMON_PATHS),
    ]
    for source, raw in sources:
        if not raw:
            continue
        path = Path(raw).expanduser()
        if not path.is_file():
            continue
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        found.append(
            {
                "path": str(path),
                "resolved": str(resolved),
                "source": source,
                "executable": os.access(path, os.X_OK),
            }
        )
    return found


def get_engine(session: Session, engine_id: str) -> EngineRecord:
    engine = session.get(EngineRecord, engine_id)
    if engine is None:
        raise EngineNotFoundError(f"No engine with ID {engine_id}.")
    return engine


def list_engines(session: Session, *, include_retired: bool = False) -> list[EngineRecord]:
    query = select(EngineRecord).order_by(EngineRecord.registered_at.desc())
    if not include_retired:
        query = query.where(EngineRecord.status == "active")
    return list(session.scalars(query))


def detected_options(engine: EngineRecord) -> dict[str, dict[str, Any]]:
    options: dict[str, dict[str, Any]] = json.loads(engine.detected_options_json)
    return options


def register_engine(
    session: Session, settings: Settings, raw_path: str | Path, *, display_name: str | None = None
) -> tuple[EngineRecord, bool]:
    """Register the program at ``raw_path``. Returns (engine, created).

    Registering the same binary at the same path again returns the existing
    engine instead of creating a duplicate.
    """
    from mythlab.engines.profiles import create_default_profile  # noqa: PLC0415 - avoids a cycle

    path = check_executable(Path(raw_path))
    sha = file_sha256(path)
    existing = session.scalars(
        select(EngineRecord).where(
            EngineRecord.binary_sha256 == sha,
            EngineRecord.binary_path == str(path),
            EngineRecord.status == "active",
        )
    ).first()
    if existing is not None:
        return existing, False
    try:
        with engine_slot(settings, holder="an engine registration", wait_seconds=5):
            info = probe(path)
    except EngineStartError as exc:
        raise EngineRegistryError(
            f"{path} did not respond as a UCI engine: {exc}. Check that it is a chess engine "
            "that supports the UCI protocol, such as Stockfish."
        ) from exc
    stat = path.stat()
    name = (display_name or info["id_name"] or path.name).strip()[:120]
    engine = EngineRecord(
        id=new_id("eng"),
        display_name=name,
        uci_id_name=info["id_name"][:200],
        uci_id_author=info["id_author"][:300],
        binary_path=str(path),
        binary_sha256=sha,
        binary_size=stat.st_size,
        binary_mtime_ns=stat.st_mtime_ns,
        detected_options_json=json.dumps(info["options"], sort_keys=True),
        status="active",
        registered_at=now(),
        last_ok_at=now(),
    )
    session.add(engine)
    session.flush()
    create_default_profile(session, settings, engine)
    return engine, True


def verify_binary(session: Session, engine: EngineRecord) -> Path:
    """Return the engine's path if it is still the registered binary, otherwise raise."""
    if engine.status != "active":
        raise EngineRegistryError(f"{engine.display_name} is retired and cannot be used.")
    path = Path(engine.binary_path)
    if not path.is_file():
        raise EngineBinaryChangedError(
            f"The engine program is missing: {path}. Reconnect or reinstall it, or register its new location."
        )
    stat = path.stat()
    if stat.st_size == engine.binary_size and stat.st_mtime_ns == engine.binary_mtime_ns:
        return path
    if file_sha256(path) != engine.binary_sha256:
        raise EngineBinaryChangedError(
            f"The program at {path} has changed since {engine.display_name} was registered "
            "(probably an upgrade). Register the path again: it becomes a new engine, and "
            "results already stored stay tied to the old binary."
        )
    # Same content with a new timestamp (for example a copy): remember the new stat.
    engine.binary_size = stat.st_size
    engine.binary_mtime_ns = stat.st_mtime_ns
    session.flush()
    return path


def retire_engine(session: Session, engine_id: str) -> EngineRecord:
    """Hide an engine from use. Profiles and checks are kept for provenance."""
    engine = get_engine(session, engine_id)
    engine.status = "retired"
    session.flush()
    return engine


def engine_to_dict(
    session: Session, engine: EngineRecord, *, details: bool = False
) -> dict[str, Any]:
    profiles = session.scalars(
        select(EngineProfileRecord)
        .where(EngineProfileRecord.engine_id == engine.id)
        .order_by(EngineProfileRecord.created_at)
    ).all()
    from mythlab.engines.profiles import profile_to_dict  # noqa: PLC0415

    out: dict[str, Any] = {
        "id": engine.id,
        "display_name": engine.display_name,
        "uci_id_name": engine.uci_id_name,
        "uci_id_author": engine.uci_id_author,
        "binary_path": engine.binary_path,
        "binary_sha256": engine.binary_sha256,
        "status": engine.status,
        "registered_at": iso(engine.registered_at),
        "last_ok_at": iso(engine.last_ok_at),
        "last_error": engine.last_error,
        "profiles": [profile_to_dict(p, engine) for p in profiles],
    }
    if details:
        out["options"] = detected_options(engine)
        checks = session.scalars(
            select(EngineCheckRecord)
            .where(EngineCheckRecord.engine_id == engine.id)
            .order_by(EngineCheckRecord.created_at.desc())
            .limit(20)
        ).all()
        out["checks"] = [check_to_dict(c) for c in checks]
    return out


def check_to_dict(check: EngineCheckRecord) -> dict[str, Any]:
    return {
        "id": check.id,
        "engine_id": check.engine_id,
        "profile_id": check.profile_id,
        "kind": check.kind,
        "job_id": check.job_id,
        "passed": check.passed,
        "summary": check.summary,
        "result": json.loads(check.result_json),
        "created_at": iso(check.created_at),
    }
