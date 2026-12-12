# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""PGN uploads: the public replacement for server file paths.

A public visitor cannot name a file on the server. Instead the browser sends
the file's bytes, which are streamed to ``uploads/<owner>/<upload id>.<ext>``
under the data directory, checked, hashed and recorded. A dataset then refers
to the upload by ID.

Checks before anything is kept:

* the size limit, enforced on the bytes actually received;
* the file name must end in ``.pgn`` or ``.pgn.zst``; the stored name is
  generated, never taken from the client;
* ``.pgn.zst`` must start with the Zstandard magic number; ``.pgn`` must look
  like text (no NUL bytes in the first 64 KiB);
* the owner's total storage quota.

Bytes go to a ``.partial`` file first and are renamed only after every check
has passed, so an interrupted or refused upload never looks like a real one.
"""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from mythlab.config import Settings
from mythlab.database.models import UploadRecord
from mythlab.database.registry import record_data_dir
from mythlab.jobs.queue import new_id, now
from mythlab.storage.datadir import require_ready
from mythlab.storage.guard import ensure_path_headroom

ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"
SNIFF_BYTES = 64 * 1024
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._ -]+")


class UploadError(ValueError):
    """The upload was refused. The message is safe to show."""


@dataclass(frozen=True, slots=True)
class UploadKind:
    suffix: str
    compressed: bool


def classify(filename: str) -> UploadKind:
    lower = filename.lower().strip()
    if lower.endswith(".pgn.zst"):
        return UploadKind(".pgn.zst", True)
    if lower.endswith(".pgn"):
        return UploadKind(".pgn", False)
    raise UploadError("Only .pgn and .pgn.zst files can be uploaded.")


def display_name(filename: str) -> str:
    base = filename.replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = _SAFE_NAME.sub("_", base).strip(" .")
    return (cleaned or "upload.pgn")[:200]


async def store_upload(
    session: Session,
    settings: Settings,
    *,
    owner_id: str,
    filename: str,
    chunks: AsyncIterator[bytes],
    max_bytes: int,
    quota_left: int | None,
) -> UploadRecord:
    kind = classify(filename)
    status = require_ready(settings)
    assert status.path is not None and status.marker is not None
    ensure_path_headroom(status.path, max_bytes)
    upload_id = new_id("upl")
    relpath = f"uploads/{owner_id}/{upload_id}{kind.suffix}"
    final = status.path / relpath
    final.parent.mkdir(parents=True, exist_ok=True)
    partial = final.with_name(final.name + ".partial")
    limit = max_bytes if quota_left is None else min(max_bytes, quota_left)
    digest = hashlib.sha256()
    size = 0
    head = b""
    try:
        fd = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            async for chunk in chunks:
                if not chunk:
                    continue
                size += len(chunk)
                if size > limit:
                    raise UploadError(_too_big_message(limit, max_bytes, quota_left))
                if len(head) < SNIFF_BYTES:
                    head += chunk[: SNIFF_BYTES - len(head)]
                digest.update(chunk)
                os.write(fd, chunk)
            os.fsync(fd)
        finally:
            os.close(fd)
        if size == 0:
            raise UploadError("The uploaded file is empty.")
        _check_content(head, kind)
        partial.replace(final)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    record_data_dir(session, status.marker, status.path)
    record = UploadRecord(
        id=upload_id,
        owner_id=owner_id,
        filename=display_name(filename),
        data_dir_id=status.marker.datadir_id,
        relpath=relpath,
        size_bytes=size,
        sha256=digest.hexdigest(),
        status="available",
        created_at=now(),
    )
    session.add(record)
    session.flush()
    return record


def _too_big_message(limit: int, max_bytes: int, quota_left: int | None) -> str:
    mb = max(1, limit // (1024 * 1024))
    if quota_left is not None and quota_left < max_bytes:
        return f"The file does not fit in the remaining storage quota ({mb} MB left)."
    return f"The file is larger than the upload limit of {mb} MB."


def _check_content(head: bytes, kind: UploadKind) -> None:
    if kind.compressed:
        if not head.startswith(ZSTD_MAGIC):
            raise UploadError(
                "The file is not Zstandard-compressed, although its name ends in .zst."
            )
    elif b"\x00" in head:
        raise UploadError("The file does not look like a PGN text file.")


def upload_path(settings: Settings, upload: UploadRecord) -> Path:
    status = require_ready(settings)
    assert status.path is not None and status.marker is not None
    if status.marker.datadir_id != upload.data_dir_id:
        raise UploadError("The uploaded file is on a data directory that is not connected.")
    return status.path / upload.relpath


def list_uploads(session: Session, owner_id: str | None) -> list[UploadRecord]:
    stmt = select(UploadRecord).where(UploadRecord.status == "available")
    if owner_id is not None:
        stmt = stmt.where(UploadRecord.owner_id == owner_id)
    return list(session.scalars(stmt.order_by(UploadRecord.created_at.desc())))


def upload_to_dict(upload: UploadRecord) -> dict[str, object]:
    return {
        "id": upload.id,
        "filename": upload.filename,
        "size_bytes": upload.size_bytes,
        "sha256": upload.sha256,
        "status": upload.status,
        "created_at": upload.created_at.isoformat(timespec="seconds"),
    }
