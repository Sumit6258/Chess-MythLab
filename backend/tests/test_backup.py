# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Nightly backups: snapshots verify and restore, manifests catch damage, retention is consistent."""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import zstandard
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import create_app
from mythlab.backup import (
    BackupError,
    latest_snapshot_age_hours,
    prune_local,
    restore_snapshot,
    snapshot_database,
    verify_manifest,
    verify_snapshot,
    write_manifest,
)
from mythlab.cli import main
from mythlab.config import Settings
from mythlab.database import DatasetRecord, UserRecord, session_scope
from mythlab.storage import init_data_dir
from tests.conftest import make_settings
from tests.test_public_mode import API, WRITE, fen_dataset, public_settings, run_jobs, sign_in

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def local(tmp_path: Path) -> Settings:
    cfg = make_settings(tmp_path)
    init_data_dir(cfg, allow_same_device=True)
    with TestClient(create_app(cfg)):  # creates and migrates the database
        pass
    return cfg


def test_snapshot_verify_and_restore_round_trip(local: Settings, tmp_path: Path) -> None:
    snap = snapshot_database(local.db_path, tmp_path / "snaps")
    assert snap.path.name.startswith("mythlab-") and snap.path.name.endswith(".db.zst")
    report = verify_snapshot(snap.path)
    assert report["alembic_revision"] is not None and "datasets" in report["rows"]  # type: ignore[operator]
    target = tmp_path / "restored" / "mythlab.db"
    restore_snapshot(snap.path, target)
    connection = sqlite3.connect(target)
    assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    connection.close()
    with pytest.raises(BackupError, match="--force"):
        restore_snapshot(snap.path, target)
    restore_snapshot(snap.path, target, force=True)
    assert list(target.parent.glob("mythlab.db.replaced-*"))  # the old file is kept, not deleted


def test_tampered_snapshot_is_refused(local: Settings, tmp_path: Path) -> None:
    snap = snapshot_database(local.db_path, tmp_path / "snaps")
    data = bytearray(snap.path.read_bytes())
    data[-10] ^= 0xFF
    snap.path.write_bytes(bytes(data))
    with pytest.raises(BackupError, match="SHA-256 mismatch"):
        verify_snapshot(snap.path)


def test_corrupt_database_never_becomes_a_snapshot(tmp_path: Path) -> None:
    broken = tmp_path / "broken.db"
    connection = sqlite3.connect(broken)
    connection.execute("CREATE TABLE t (x)")
    connection.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(5000)])
    connection.commit()
    connection.close()
    raw = bytearray(broken.read_bytes())
    raw[4096 : 4096 + 12] = b"\xff" * 12  # damage the header of the first table page
    broken.write_bytes(bytes(raw))
    with pytest.raises((BackupError, sqlite3.DatabaseError)):
        snapshot_database(broken, tmp_path / "snaps")
    assert not list((tmp_path / "snaps").glob("*.db.zst"))


def test_manifest_detects_missing_and_changed_files(tmp_path: Path) -> None:
    root = tmp_path / "data"
    (root / "datasets" / "ds_1").mkdir(parents=True)
    (root / "datasets" / "ds_1" / "part-00000.parquet").write_bytes(b"abc")
    (root / "uploads").mkdir()
    (root / "uploads" / "u.pgn").write_bytes(b"1. e4 *")
    (root / "scratch").mkdir()
    (root / "scratch" / "tmp.bin").write_bytes(b"skip me")
    (root / "datasets" / "x.partial").write_bytes(b"skip me too")
    manifest = tmp_path / "m.sha256"
    assert write_manifest(root, manifest) == 2
    assert verify_manifest(root, manifest).ok
    (root / "uploads" / "u.pgn").write_bytes(b"1. d4 *")
    (root / "datasets" / "ds_1" / "part-00000.parquet").unlink()
    report = verify_manifest(root, manifest)
    assert report.mismatched == ["uploads/u.pgn"]
    assert report.missing == ["datasets/ds_1/part-00000.parquet"]
    manifest.write_text("00  ../../etc/passwd\n")
    with pytest.raises(BackupError, match="escapes"):
        verify_manifest(root, manifest)


def test_prune_only_touches_its_own_old_files(tmp_path: Path) -> None:
    folder = tmp_path / "backups"
    folder.mkdir()
    now = datetime(2026, 12, 31, tzinfo=UTC)
    old, new = now - timedelta(days=10), now - timedelta(days=1)
    for stamp in (old, new):
        name = f"mythlab-{stamp:%Y%m%dT%H%M%SZ}.db.zst"
        (folder / name).write_bytes(b"x")
        (folder / f"{name}.sha256").write_text("x")
        (folder / f"data-manifest-{stamp:%Y%m%dT%H%M%SZ}.sha256").write_text("x")
    (folder / "notes.txt").write_text("keep")
    removed = prune_local(folder, keep_days=7, now=now)
    assert len(removed) == 3 and (folder / "notes.txt").exists()
    assert latest_snapshot_age_hours(folder, now=now) == pytest.approx(24.0)


def test_backup_cli_and_readiness(tmp_path: Path) -> None:
    cfg = public_settings(tmp_path, backup_max_age_hours=36)
    init_data_dir(cfg, allow_same_device=True)
    application = create_app(cfg)
    with TestClient(application, base_url=API) as client:
        assert client.get("/api/ready").json()["checks"]["backup"] is False  # none yet
        assert main(["backup", "db"], cfg) == 0
        assert client.get("/api/ready").json()["checks"]["backup"] is True
    snap = sorted((cfg.db_path.parent / "backups").glob("*.db.zst"))[0]
    assert main(["backup", "verify", str(snap)], cfg) == 0
    assert main(["backup", "manifest"], cfg) == 0
    manifest = sorted((cfg.db_path.parent / "backups").glob("data-manifest-*.sha256"))[0]
    assert main(["backup", "verify-data", str(manifest)], cfg) == 0
    assert main(["backup", "status", "--max-age-hours", "1"], cfg) == 0


def test_restore_drill_keeps_deleted_accounts_deleted(tmp_path: Path) -> None:
    """Snapshot, then an account is deleted and purged; restoring the snapshot must not bring it back."""
    from fastapi import FastAPI

    from mythlab.access.deletion import purge_due
    from mythlab.jobs.queue import now
    from tests.test_public_mode import FakeGitHub

    cfg = public_settings(tmp_path)
    init_data_dir(cfg, allow_same_device=True)
    application: FastAPI = create_app(cfg)
    application.state.github_client_factory = lambda _s: FakeGitHub()
    with TestClient(application, base_url=API):
        user = sign_in(application, 21)
        dataset_id = fen_dataset(user, "before backup")["dataset"]["id"]
        run_jobs(cfg)
        assert main(["backup", "db"], cfg) == 0  # tonight's snapshot
        user.post("/api/account/delete", json={"confirm_login": "player21"}, headers=WRITE)
        with session_scope(application.state.session_factory) as session:
            purge_due(session, cfg, at=now() + timedelta(days=8))
        application.state.session_factory.kw["bind"].dispose()
    snap = sorted((cfg.db_path.parent / "backups").glob("*.db.zst"))[0]
    assert main(["backup", "restore-db", str(snap), "--force"], cfg) == 0
    with TestClient(create_app(cfg), base_url=API) as client:  # start-up reapplies the ledger
        assert client.get("/api/session").json()["mode"] == "public"
        factory = client.app.state.session_factory  # type: ignore[attr-defined]
        with session_scope(factory) as session:
            assert session.scalars(select(UserRecord)).all() == []
            assert session.get(DatasetRecord, dataset_id) is None


# ------------------------------------------------------------------ configuration agrees


def test_retention_is_the_same_everywhere() -> None:
    days = Settings.model_fields["backup_retention_days"].default
    grace = Settings.model_fields["deletion_grace_days"].default
    assert (days, grace) == (30, 7)
    litestream = (REPO / "deploy" / "litestream.yml").read_text()
    assert re.search(r"retention:\s*(\d+)h", litestream).group(1) == str(days * 24)  # type: ignore[union-attr]
    nightly = (REPO / "deploy" / "backup" / "nightly.sh").read_text()
    assert f'RETENTION_DAYS="${{RETENTION_DAYS:-{days}}}"' in nightly
    privacy = (REPO / "frontend" / "src" / "pages" / "PrivacyPage.tsx").read_text()
    assert "backup_retention_days ?? 30" in privacy and "deletion_grace_days ?? 7" in privacy


def test_snapshot_compression_is_plain_zstd(local: Settings, tmp_path: Path) -> None:
    """A snapshot can be restored with the standard zstd tool alone."""
    snap = snapshot_database(local.db_path, tmp_path / "snaps")
    raw = zstandard.ZstdDecompressor().decompress(snap.path.read_bytes(), max_output_size=1 << 30)
    assert raw.startswith(b"SQLite format 3\x00")
