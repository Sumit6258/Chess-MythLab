# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Download the Lichess puzzle database into the data directory.

The file goes to ``<data dir>/imports/lichess-puzzles/`` on the external
drive and nowhere else:

* The data directory must be ready, and on a different disk from the
  repository unless that is explicitly allowed (as with ``storage init``).
* The size the server announces must fit under a cap and leave the usual
  reserve free on the drive; the download stops if the body grows past it.
* Bytes go to a ``.download`` file. An interrupted download (network error,
  Ctrl-C, unplugged drive) keeps it, and running the command again continues
  with an HTTP Range request. Only a complete file is renamed into place.
* The SHA-256 of the finished file, its size, the URL and the time are
  recorded in ``source.json`` next to it, for the collection's provenance.

Only the fixed Lichess URL (or one passed explicitly) is requested. The file is
data, never executed.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import mythlab
from mythlab.config import Settings
from mythlab.storage import require_ready
from mythlab.storage.atomic import write_json_atomic
from mythlab.storage.guard import GB, ensure_path_headroom

SOURCE_URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"
SOURCE_NAME = "Lichess puzzle database"
SOURCE_LICENCE = "CC0-1.0"
FILE_NAME = "lichess_db_puzzle.csv.zst"
SOURCE_DIR = Path("imports") / "lichess-puzzles"
MAX_BYTES = 3 * GB
CHUNK = 1024 * 1024
TIMEOUT = 60.0
RETRIES = 5


class DownloadError(RuntimeError):
    pass


class Response(Protocol):
    status: int
    headers: dict[str, str]

    def read(self, size: int) -> bytes: ...
    def close(self) -> None: ...


Opener = Callable[[str, dict[str, str], float], Response]


@dataclass
class _UrllibResponse:
    status: int
    headers: dict[str, str]
    _stream: Any  # an http.client.HTTPResponse, or the HTTPError that wraps one

    def read(self, size: int) -> bytes:
        data: bytes = self._stream.read(size)
        return data

    def close(self) -> None:
        self._stream.close()


def urllib_opener(url: str, headers: dict[str, str], timeout: float) -> Response:
    request = urllib.request.Request(url, headers=headers, method="GET")  # noqa: S310 - fixed https URL
    try:
        stream = urllib.request.urlopen(request, timeout=timeout)  # noqa: S310
    except urllib.error.HTTPError as exc:
        return _UrllibResponse(
            exc.code, {k.lower(): v for k, v in (exc.headers or {}).items()}, exc
        )
    return _UrllibResponse(stream.status, {k.lower(): v for k, v in stream.headers.items()}, stream)


def source_paths(settings: Settings) -> tuple[Path, Path, Path]:
    """The file, its ``.download`` partial and its ``source.json``."""
    status = require_ready(settings)
    assert status.path is not None
    folder = status.path / SOURCE_DIR
    return folder / FILE_NAME, folder / f"{FILE_NAME}.download", folder / "source.json"


def read_source_record(settings: Settings) -> dict[str, object] | None:
    _, _, record = source_paths(settings)
    try:
        value = json.loads(record.read_text())
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _total_size(response: Response, offset: int) -> int | None:
    if response.status == 206:
        content_range = response.headers.get("content-range", "")
        total = content_range.rsplit("/", 1)[-1]
        return int(total) if total.isdigit() else None
    length = response.headers.get("content-length", "")
    return int(length) if length.isdigit() else None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def download(  # noqa: PLR0912, PLR0915 - one linear procedure with explicit checks
    settings: Settings,
    *,
    url: str = SOURCE_URL,
    allow_same_device: bool = False,
    force: bool = False,
    max_bytes: int = MAX_BYTES,
    opener: Opener = urllib_opener,
    progress: Callable[[int, int | None], None] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, object]:
    """Download (or finish downloading) the puzzle file; return its source record."""
    if not url.startswith("https://"):
        raise DownloadError("Only https:// URLs are allowed.")
    status = require_ready(settings)
    if status.same_device_as_repo and not allow_same_device:
        raise DownloadError(
            f"The data directory {status.path} is on the same disk as the repository. The puzzle "
            "file belongs on the external drive; check CHESSMYTHLAB_DATA_DIR, or pass "
            "--allow-same-device to override."
        )
    final, partial, record_path = source_paths(settings)
    final.parent.mkdir(parents=True, exist_ok=True)
    if final.exists() and not partial.exists() and not force:
        existing = read_source_record(settings)
        if existing and existing.get("size_bytes") == final.stat().st_size:
            return {**existing, "already_present": True}

    attempt = 0
    total: int | None = None
    while True:
        offset = partial.stat().st_size if partial.exists() else 0
        headers = {"User-Agent": f"ChessMythLab/{mythlab.__version__} (puzzle download)"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        try:
            response = opener(url, headers, TIMEOUT)
        except (OSError, urllib.error.URLError) as exc:
            attempt += 1
            if attempt > RETRIES:
                raise DownloadError(
                    f"Could not reach {url}: {exc}. Run the command again to retry."
                ) from exc
            sleep(min(2.0**attempt, 30.0))
            continue
        try:
            if response.status == 416 and offset:
                # The partial file already holds everything (or more than) the server has.
                total = offset
                break
            if offset and response.status == 200:
                offset = 0  # the server ignored the Range request: start again
                partial.unlink(missing_ok=True)
            if response.status not in (200, 206):
                raise DownloadError(f"{url} answered with HTTP {response.status}.")
            total = _total_size(response, offset)
            if total is not None and total > max_bytes:
                raise DownloadError(
                    f"The server announces {total / GB:.2f} GB, more than the {max_bytes / GB:.1f} GB cap."
                )
            ensure_path_headroom(final.parent, (total or max_bytes) - offset)
            with partial.open("ab") as out:
                written = offset
                while True:
                    try:
                        block = response.read(CHUNK)
                    except OSError:
                        break  # a dropped connection: resume from what was written
                    if not block:
                        break
                    written += len(block)
                    if written > max_bytes:
                        raise DownloadError(
                            f"The download grew past the {max_bytes / GB:.1f} GB cap."
                        )
                    out.write(block)
                    if progress:
                        progress(written, total)
                out.flush()
        finally:
            response.close()
        size = partial.stat().st_size
        if total is None or size >= total:
            break
        attempt += 1
        if attempt > RETRIES:
            raise DownloadError(
                f"The download stopped at {size:,} of {total:,} bytes. Run the command again to continue."
            )
        sleep(min(2.0**attempt, 30.0))

    size = partial.stat().st_size if partial.exists() else 0
    if size == 0:
        raise DownloadError("The server sent an empty file.")
    if total is not None and size != total:
        raise DownloadError(
            f"The file has {size:,} bytes but the server announced {total:,}. Delete "
            f"{partial.name} and run the command again."
        )
    partial.replace(final)
    record: dict[str, object] = {
        "source_name": SOURCE_NAME,
        "source_url": url,
        "licence": SOURCE_LICENCE,
        "file": FILE_NAME,
        "size_bytes": size,
        "sha256": _sha256(final),
        "retrieved_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "software": f"Chess MythLab {mythlab.__version__}",
    }
    write_json_atomic(record_path, record)
    return record
