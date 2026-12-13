# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Permanent deletion in public mode, and keeping deleted data deleted after a restore.

Local mode never deletes anything: removing a dataset moves it to ``trash/``
and emptying the trash stays the user's decision. Every function here that
deletes files refuses to run unless the settings say ``mode == "public"``.

Public mode needs real deletion: quotas must free up, and people who delete
their account expect their data to go. The rule (owner decision 9) is:

* A removal or account deletion is recorded in the deletion ledger with
  ``purge_after = requested + deletion_grace_days`` (7 days by default). The
  object disappears from the service at once.
* After the grace period, ``purge_due`` deletes the files and database rows.
  The worker runs it periodically; ``mythlab deletions purge`` runs it by hand.

Backups. The database is replicated continuously and snapshotted daily, and
the data directory is copied nightly. A backup can therefore contain data that
was later deleted. Two copies of the ledger make sure such data never comes
back into service:

1. the ``deletion_ledger`` table, replicated with the database, and
2. an append-only file, ``system/deletion-ledger.jsonl`` in the data
   directory, written and flushed on every ledger change and copied with the
   data directory.

``reapply_ledger`` merges every ledger copy it is given with the table and
deletes again whatever the merged ledger says is deleted. The API runs it at
every start in public mode, and the restore procedure in
docs/setup/DEPLOYMENT.md runs it explicitly with every ledger copy available.
Whichever copy is newest wins, so restoring an older database snapshot cannot
resurrect a deleted account or dataset. Backups themselves expire after
``backup_retention_days``; both periods are stated in the privacy notice.
"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal, cast

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from mythlab.config import Settings
from mythlab.database.models import (
    DatasetRecord,
    DeletionLedgerRecord,
    JobRecord,
    QuotaUsageRecord,
    SessionRecord,
    UploadRecord,
    UserRecord,
)
from mythlab.jobs.queue import ACTIVE, aware, new_id, now
from mythlab.storage.datadir import DataDirError, require_ready

ObjectType = Literal["dataset", "upload", "user"]
StateName = Literal["scheduled", "cancelled", "purged"]
LEDGER_RELPATH = Path("system") / "deletion-ledger.jsonl"


class DeletionError(RuntimeError):
    pass


def _require_public(settings: Settings) -> None:
    if not settings.is_public:
        raise DeletionError(
            "Permanent deletion only exists in public mode; local mode never deletes data."
        )


# ------------------------------------------------------------------ ledger file


def ledger_file(settings: Settings) -> Path | None:
    try:
        status = require_ready(settings)
    except DataDirError:
        return None
    assert status.path is not None
    return status.path / LEDGER_RELPATH


def _append_event(settings: Settings, event: dict[str, Any]) -> None:
    """Append one event and flush it to disk before the database commit proceeds."""
    path = ledger_file(settings)
    if path is None:
        raise DeletionError(
            "The data directory is not available, so the deletion cannot be recorded."
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event, sort_keys=True) + "\n"
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, line.encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)


def _event(kind: str, entry: DeletionLedgerRecord, at: datetime) -> dict[str, Any]:
    return {
        "event": kind,
        "object_type": entry.object_type,
        "object_id": entry.object_id,
        "owner_id": entry.owner_id,
        "at": at.isoformat(),
        "purge_after": aware(entry.purge_after).isoformat() if entry.purge_after else None,  # type: ignore[union-attr]
    }


# ------------------------------------------------------------------ scheduling


def schedule(
    session: Session, settings: Settings, object_type: ObjectType, object_id: str, owner_id: str
) -> DeletionLedgerRecord:
    _require_public(settings)
    stamp = now()
    purge_after = stamp + timedelta(days=settings.deletion_grace_days)
    entry = session.scalars(
        select(DeletionLedgerRecord).where(
            DeletionLedgerRecord.object_type == object_type,
            DeletionLedgerRecord.object_id == object_id,
        )
    ).one_or_none()
    if entry is None:
        entry = DeletionLedgerRecord(
            id=new_id("del"),
            object_type=object_type,
            object_id=object_id,
            owner_id=owner_id,
            requested_at=stamp,
            purge_after=purge_after,
        )
        session.add(entry)
    elif entry.purged_at is None:
        entry.requested_at, entry.purge_after, entry.cancelled_at = stamp, purge_after, None
    session.flush()
    _append_event(settings, _event("scheduled", entry, stamp))
    return entry


def cancel(session: Session, settings: Settings, object_type: ObjectType, object_id: str) -> bool:
    _require_public(settings)
    entry = session.scalars(
        select(DeletionLedgerRecord).where(
            DeletionLedgerRecord.object_type == object_type,
            DeletionLedgerRecord.object_id == object_id,
            DeletionLedgerRecord.purged_at.is_(None),
            DeletionLedgerRecord.cancelled_at.is_(None),
        )
    ).one_or_none()
    if entry is None:
        return False
    stamp = now()
    entry.cancelled_at = stamp
    session.flush()
    _append_event(settings, _event("cancelled", entry, stamp))
    return True


def pending_for(
    session: Session, object_type: ObjectType, object_id: str
) -> DeletionLedgerRecord | None:
    return session.scalars(
        select(DeletionLedgerRecord).where(
            DeletionLedgerRecord.object_type == object_type,
            DeletionLedgerRecord.object_id == object_id,
            DeletionLedgerRecord.purged_at.is_(None),
            DeletionLedgerRecord.cancelled_at.is_(None),
        )
    ).one_or_none()


# ------------------------------------------------------------------ account deletion


def request_account_deletion(
    session: Session, settings: Settings, user: UserRecord
) -> DeletionLedgerRecord:
    """Sign the user out everywhere and schedule permanent deletion."""
    _require_public(settings)
    user.status = "pending_deletion"
    user.deletion_requested_at = now()
    session.execute(delete(SessionRecord).where(SessionRecord.user_id == user.id))
    for job in session.scalars(
        select(JobRecord).where(JobRecord.owner_id == user.id, JobRecord.status.in_(ACTIVE))
    ):
        if job.status == "queued":
            job.status, job.status_reason, job.finished_at = (
                "cancelled",
                "Account deletion requested.",
                now(),
            )
        else:
            job.cancel_requested = True
    return schedule(session, settings, "user", user.id, user.id)


def cancel_account_deletion(session: Session, settings: Settings, user: UserRecord) -> bool:
    _require_public(settings)
    cancelled = cancel(session, settings, "user", user.id)
    if cancelled:
        user.status = "active"
        user.deletion_requested_at = None
    return cancelled


# ------------------------------------------------------------------ purging


@dataclass
class PurgeReport:
    purged: list[str]
    skipped: list[str]


def purge_due(session: Session, settings: Settings, *, at: datetime | None = None) -> PurgeReport:
    """Delete everything whose grace period has ended. Idempotent."""
    _require_public(settings)
    stamp = at or now()
    report = PurgeReport([], [])
    due = session.scalars(
        select(DeletionLedgerRecord).where(
            DeletionLedgerRecord.purged_at.is_(None),
            DeletionLedgerRecord.cancelled_at.is_(None),
            DeletionLedgerRecord.purge_after <= stamp,
        )
    ).all()
    for entry in due:
        try:
            _purge_object(session, settings, entry.object_type, entry.object_id)  # type: ignore[arg-type]
        except _StillRunningError:
            report.skipped.append(entry.object_id)
            continue
        entry.purged_at = now()
        session.flush()
        _append_event(settings, _event("purged", entry, entry.purged_at))
        report.purged.append(entry.object_id)
    return report


class _StillRunningError(Exception):
    """A job is still writing into the object; try again on the next pass."""


def _purge_object(
    session: Session, settings: Settings, object_type: ObjectType, object_id: str
) -> None:
    if object_type == "dataset":
        _purge_dataset(session, settings, object_id)
    elif object_type == "upload":
        _purge_upload(session, settings, object_id)
    elif object_type == "user":
        _purge_user(session, settings, object_id)


def _data_root(settings: Settings) -> Path | None:
    try:
        status = require_ready(settings)
    except DataDirError:
        return None
    return status.path


def _remove_tree(path: Path, root: Path) -> None:
    """Delete a file or folder, but only inside the data directory."""
    resolved = path.resolve()
    if root.resolve() not in resolved.parents:
        raise DeletionError("Refusing to delete outside the data directory.")
    if resolved.is_dir() and not resolved.is_symlink():
        shutil.rmtree(resolved)
    elif resolved.exists() or resolved.is_symlink():
        resolved.unlink()


def _purge_dataset(session: Session, settings: Settings, dataset_id: str) -> None:
    dataset = session.get(DatasetRecord, dataset_id)
    jobs = session.scalars(
        select(JobRecord).where(JobRecord.payload_json.contains(f'"{dataset_id}"'))
    ).all()
    if any(j.status == "running" for j in jobs):
        raise _StillRunningError
    root = _data_root(settings)
    if root is None:
        raise _StillRunningError  # storage offline: retry later rather than lose track
    for candidate in [
        root / "datasets" / dataset_id,
        *sorted((root / "trash").glob(f"{dataset_id}-*")),
    ]:
        if candidate.exists():
            _remove_tree(candidate, root)
    for job in jobs:
        session.delete(job)
    if dataset is not None:
        session.delete(dataset)
    session.flush()


def _purge_upload(session: Session, settings: Settings, upload_id: str) -> None:
    upload = session.get(UploadRecord, upload_id)
    root = _data_root(settings)
    if root is None:
        raise _StillRunningError
    if upload is not None:
        target = root / upload.relpath
        if target.exists():
            _remove_tree(target, root)
        session.delete(upload)
        session.flush()


def _purge_user(session: Session, settings: Settings, user_id: str) -> None:
    dataset_ids = list(
        session.scalars(select(DatasetRecord.id).where(DatasetRecord.owner_id == user_id))
    )
    upload_ids = list(
        session.scalars(select(UploadRecord.id).where(UploadRecord.owner_id == user_id))
    )
    for dataset_id in dataset_ids:
        _purge_dataset(session, settings, dataset_id)
    for upload_id in upload_ids:
        _purge_upload(session, settings, upload_id)
    from mythlab.compiler.service import purge_owner  # noqa: PLC0415 - avoids an import cycle

    purge_owner(session, user_id)
    root = _data_root(settings)
    if root is not None and (root / "uploads" / user_id).exists():
        _remove_tree(root / "uploads" / user_id, root)
    session.execute(delete(JobRecord).where(JobRecord.owner_id == user_id))
    session.execute(delete(SessionRecord).where(SessionRecord.user_id == user_id))
    session.execute(delete(QuotaUsageRecord).where(QuotaUsageRecord.subject == f"user:{user_id}"))
    user = session.get(UserRecord, user_id)
    if user is not None:
        session.delete(user)
    # Child objects scheduled separately are now gone too; close their entries.
    for entry in session.scalars(
        select(DeletionLedgerRecord).where(
            DeletionLedgerRecord.owner_id == user_id,
            DeletionLedgerRecord.object_type != "user",
            DeletionLedgerRecord.purged_at.is_(None),
        )
    ):
        entry.purged_at = now()
    session.flush()


# ------------------------------------------------------------------ reapply after restore


@dataclass(frozen=True, slots=True)
class LedgerState:
    object_type: ObjectType
    object_id: str
    owner_id: str
    state: StateName
    at: datetime
    purge_after: datetime


def read_ledger_events(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    if not path.is_file():
        return events
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue  # a torn final line after a crash is ignored, never fatal
        if isinstance(item, dict) and item.get("object_type") in {"dataset", "upload", "user"}:
            events.append(item)
    return events


def _merge(
    entries: Iterable[DeletionLedgerRecord], events: Iterable[dict[str, Any]]
) -> dict[tuple[str, str], LedgerState]:
    """Latest state per object across all copies. ``purged`` is final."""
    merged: dict[tuple[str, str], LedgerState] = {}

    def offer(candidate: LedgerState) -> None:
        key = (candidate.object_type, candidate.object_id)
        current = merged.get(key)
        if current is None or (
            current.state != "purged"
            and (candidate.state == "purged" or candidate.at >= current.at)
        ):
            merged[key] = candidate

    for e in entries:
        requested, purge_after = aware(e.requested_at), aware(e.purge_after)
        assert requested is not None and purge_after is not None
        kind = cast(ObjectType, e.object_type)
        stamps: list[tuple[StateName, datetime | None]] = [
            ("scheduled", requested),
            ("cancelled", aware(e.cancelled_at)),
            ("purged", aware(e.purged_at)),
        ]
        for state, at in stamps:
            if at is not None:
                offer(LedgerState(kind, e.object_id, e.owner_id, state, at, purge_after))
    for ev in events:
        try:
            at = datetime.fromisoformat(ev["at"])
            purge_after = datetime.fromisoformat(ev["purge_after"]) if ev.get("purge_after") else at
            state = ev["event"]
        except (KeyError, TypeError, ValueError):
            continue
        if state not in {"scheduled", "cancelled", "purged"}:
            continue
        state = cast(StateName, state)
        offer(
            LedgerState(
                cast(ObjectType, ev["object_type"]),
                str(ev["object_id"]),
                str(ev.get("owner_id", "")),
                state,
                at,
                purge_after,
            )
        )
    return merged


@dataclass
class ReapplyReport:
    added: int
    repurged: list[str]
    rescheduled: list[str]
    purged: list[str]


def reapply_ledger(
    session: Session, settings: Settings, extra_ledgers: Iterable[Path] = ()
) -> ReapplyReport:
    """Make the database and data directory agree with the newest known ledger."""
    _require_public(settings)
    events: list[dict[str, Any]] = []
    own = ledger_file(settings)
    for path in [*(p for p in [own] if p is not None), *extra_ledgers]:
        events.extend(read_ledger_events(path))
    rows = session.scalars(select(DeletionLedgerRecord)).all()
    by_key = {(r.object_type, r.object_id): r for r in rows}
    merged = _merge(rows, events)
    report = ReapplyReport(0, [], [], [])
    for key, item in merged.items():
        row = by_key.get(key)
        if row is None:
            row = DeletionLedgerRecord(
                id=new_id("del"),
                object_type=item.object_type,
                object_id=item.object_id,
                owner_id=item.owner_id,
                requested_at=item.at,
                purge_after=item.purge_after,
            )
            session.add(row)
            report.added += 1
        if item.state == "purged":
            _purge_object(session, settings, item.object_type, item.object_id)
            if row.purged_at is None:
                row.purged_at = item.at
            report.repurged.append(item.object_id)
        elif item.state == "scheduled":
            row.cancelled_at = None
            row.purge_after = item.purge_after
            if _hide(session, item):
                report.rescheduled.append(item.object_id)
        elif item.state == "cancelled" and row.cancelled_at is None:
            row.cancelled_at = item.at
        session.flush()
    report.purged = purge_due(session, settings).purged
    # The file now matches the merged view; append the reconciled state so the
    # local copy is complete even if it was older than the database.
    if own is not None and report.added + len(report.repurged) + len(report.rescheduled):
        for row in session.scalars(select(DeletionLedgerRecord)):
            state = "purged" if row.purged_at else "cancelled" if row.cancelled_at else "scheduled"
            _append_event(settings, _event(state, row, now()))
    return report


def _hide(session: Session, item: LedgerState) -> bool:
    """A pending deletion restored from an older backup must not reappear."""
    if item.object_type == "dataset":
        dataset = session.get(DatasetRecord, item.object_id)
        if dataset is not None and dataset.status != "removed":
            dataset.status = "removed"
            return True
    elif item.object_type == "upload":
        upload = session.get(UploadRecord, item.object_id)
        if upload is not None and upload.status != "removed":
            upload.status = "removed"
            return True
    elif item.object_type == "user":
        user = session.get(UserRecord, item.object_id)
        if user is not None and user.status != "pending_deletion":
            user.status = "pending_deletion"
            user.deletion_requested_at = item.at
            session.execute(delete(SessionRecord).where(SessionRecord.user_id == user.id))
            return True
    return False


def owner_storage_bytes(session: Session, owner_id: str) -> int:
    datasets = session.scalars(
        select(DatasetRecord.size_bytes).where(
            DatasetRecord.owner_id == owner_id, DatasetRecord.status != "removed"
        )
    ).all()
    uploads = session.scalars(
        select(UploadRecord.size_bytes).where(
            UploadRecord.owner_id == owner_id, UploadRecord.status != "removed"
        )
    ).all()
    return int(sum(datasets) + sum(uploads))


def owner_active_datasets(session: Session, owner_id: str) -> int:
    return len(
        session.scalars(
            select(DatasetRecord.id).where(
                DatasetRecord.owner_id == owner_id, DatasetRecord.status != "removed"
            )
        ).all()
    )
