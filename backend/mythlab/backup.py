# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Backups that can be verified and restored without any other tool.

Two independent backups protect the public server (docs/setup/DEPLOYMENT.md):

1. **Litestream** replicates every database change to R2 within seconds:
   point-in-time recovery, but restorable only with Litestream.
2. **Nightly snapshots** made here: a plain SQLite file taken with SQLite's
   online backup API, checked with ``PRAGMA integrity_check``, compressed
   with Zstandard and described by a SHA-256 file; plus a SHA-256 manifest
   of every file in the data directory. rclone copies them to R2 under dated
   prefixes. Restoring needs only this module (or ``zstd`` and ``sqlite3``).

Nothing here deletes user data. ``prune_local`` removes only old snapshot
files that this module itself wrote into the snapshot folder.
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import zstandard

CHUNK = 1024 * 1024
SNAPSHOT_RE = re.compile(r"^mythlab-(\d{8}T\d{6}Z)\.db\.zst(\.sha256)?$")
MANIFEST_RE = re.compile(r"^data-manifest-(\d{8}T\d{6}Z)\.sha256$")
# Never part of a data backup: half-written files and per-process scratch.
EXCLUDED_SUFFIXES = (".partial", ".tmp")
EXCLUDED_DIRS = frozenset({"scratch"})


class BackupError(RuntimeError):
    """A backup could not be made or did not verify. The message says why."""


def _stamp(at: datetime | None = None) -> str:
    return (at or datetime.now(UTC)).strftime("%Y%m%dT%H%M%SZ")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def _integrity(path: Path) -> None:
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        result = connection.execute("PRAGMA integrity_check").fetchall()
    finally:
        connection.close()
    if result != [("ok",)]:
        raise BackupError(f"SQLite integrity check failed: {result[:5]}")


# ------------------------------------------------------------------ database


@dataclass(frozen=True, slots=True)
class Snapshot:
    path: Path
    sha256: str
    size_bytes: int
    raw_bytes: int


def snapshot_database(db_path: Path, output_dir: Path, *, at: datetime | None = None) -> Snapshot:
    """Copy the live database consistently, verify it, compress it and record its hash.

    The online backup API copies a consistent state while the API and worker
    keep running; WAL contents are included. The copy is checked before it is
    compressed, so a snapshot file always holds a database that passed
    ``integrity_check``.
    """
    if not db_path.is_file():
        raise BackupError(f"Database not found at {db_path}.")
    output_dir.mkdir(parents=True, exist_ok=True)
    name = f"mythlab-{_stamp(at)}.db.zst"
    target = output_dir / name
    with tempfile.TemporaryDirectory(dir=output_dir, prefix=".snapshot-") as tmp:
        raw = Path(tmp) / "mythlab.db"
        source = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        copy = sqlite3.connect(raw)
        try:
            source.backup(copy)
        finally:
            copy.close()
            source.close()
        _integrity(raw)
        partial = target.with_name(name + ".partial")
        with raw.open("rb") as src, partial.open("wb") as dst:
            zstandard.ZstdCompressor(level=10, threads=0).copy_stream(src, dst)
            dst.flush()
            os.fsync(dst.fileno())
        raw_size = raw.stat().st_size
    partial.replace(target)
    digest = sha256_file(target)
    (output_dir / f"{name}.sha256").write_text(f"{digest}  {name}\n", encoding="utf-8")
    return Snapshot(target, digest, target.stat().st_size, raw_size)


def verify_snapshot(path: Path) -> dict[str, object]:
    """Check the hash file, decompress to a temporary file and run integrity_check."""
    if not path.is_file():
        raise BackupError(f"Snapshot not found: {path}.")
    hash_file = path.with_name(path.name + ".sha256")
    if not hash_file.is_file():
        raise BackupError(f"Missing hash file {hash_file.name}.")
    expected = hash_file.read_text(encoding="utf-8").split()[0]
    actual = sha256_file(path)
    if actual != expected:
        raise BackupError(f"SHA-256 mismatch for {path.name}: expected {expected}, got {actual}.")
    with tempfile.TemporaryDirectory(prefix="mythlab-verify-") as tmp:
        raw = Path(tmp) / "mythlab.db"
        _decompress(path, raw)
        _integrity(raw)
        connection = sqlite3.connect(f"file:{raw}?mode=ro", uri=True)
        try:
            tables = [
                r[0]
                for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            ]
            counts = {
                t: connection.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]  # noqa: S608 - names from sqlite_master
                for t in sorted(tables)
                if not t.startswith("sqlite_")
            }
            revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        finally:
            connection.close()
    return {"sha256": actual, "alembic_revision": revision[0] if revision else None, "rows": counts}


def restore_snapshot(path: Path, db_path: Path, *, force: bool = False) -> None:
    """Verify a snapshot and install it as the database. The services must be stopped.

    Refuses to overwrite an existing database unless ``force`` is set; the
    replaced files are kept beside it with a ``.replaced-<time>`` suffix.
    """
    verify_snapshot(path)
    if db_path.exists() and not force:
        raise BackupError(f"{db_path} exists. Stop the services, then repeat with --force.")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    staged = db_path.with_name(db_path.name + ".restoring")
    _decompress(path, staged)
    _integrity(staged)
    stamp = _stamp()
    for suffix in ("", "-wal", "-shm"):
        current = Path(str(db_path) + suffix)
        if current.exists():
            current.rename(Path(f"{current}.replaced-{stamp}"))
    staged.replace(db_path)


def _decompress(source: Path, target: Path) -> None:
    with source.open("rb") as src, target.open("wb") as dst:
        zstandard.ZstdDecompressor().copy_stream(src, dst)


# ------------------------------------------------------------------ data directory


def iter_data_files(root: Path) -> Iterator[Path]:
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(root)
        if relative.parts and relative.parts[0] in EXCLUDED_DIRS:
            continue
        if path.name.endswith(EXCLUDED_SUFFIXES) or path.name.startswith(".snapshot-"):
            continue
        yield path


def write_manifest(root: Path, output: Path) -> int:
    """A ``sha256sum``-compatible list of every backed-up file under ``root``."""
    if not root.is_dir():
        raise BackupError(f"Data directory not found: {root}.")
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(output.name + ".partial")
    count = 0
    with partial.open("w", encoding="utf-8") as handle:
        for path in iter_data_files(root):
            handle.write(f"{sha256_file(path)}  {path.relative_to(root).as_posix()}\n")
            count += 1
    partial.replace(output)
    return count


@dataclass
class ManifestReport:
    checked: int
    missing: list[str]
    mismatched: list[str]

    @property
    def ok(self) -> bool:
        return not self.missing and not self.mismatched


def verify_manifest(root: Path, manifest: Path) -> ManifestReport:
    """Check that every file listed in ``manifest`` exists under ``root`` with that hash."""
    report = ManifestReport(0, [], [])
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, _, relative = line.partition("  ")
        target = (root / relative).resolve()
        if root.resolve() not in target.parents:
            raise BackupError(f"Manifest entry escapes the data directory: {relative}")
        report.checked += 1
        if not target.is_file():
            report.missing.append(relative)
        elif sha256_file(target) != digest:
            report.mismatched.append(relative)
    return report


# ------------------------------------------------------------------ retention


def prune_local(folder: Path, keep_days: int, *, now: datetime | None = None) -> list[str]:
    """Delete snapshot and manifest files older than ``keep_days`` from the snapshot folder.

    Only files whose names this module generates are considered; anything
    else in the folder is left alone.
    """
    cutoff = (now or datetime.now(UTC)) - timedelta(days=keep_days)
    removed: list[str] = []
    if not folder.is_dir():
        return removed
    for path in sorted(folder.iterdir()):
        match = SNAPSHOT_RE.match(path.name) or MANIFEST_RE.match(path.name)
        if not match or not path.is_file():
            continue
        taken = datetime.strptime(match.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        if taken < cutoff:
            path.unlink()
            removed.append(path.name)
    return removed


def latest_snapshot_age_hours(folder: Path, *, now: datetime | None = None) -> float | None:
    """Hours since the newest snapshot in ``folder``, for monitoring; None if there is none."""
    newest: datetime | None = None
    if folder.is_dir():
        for path in folder.iterdir():
            match = SNAPSHOT_RE.match(path.name)
            if match and not match.group(2):
                taken = datetime.strptime(match.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
                newest = taken if newest is None or taken > newest else newest
    if newest is None:
        return None
    return ((now or datetime.now(UTC)) - newest).total_seconds() / 3600
