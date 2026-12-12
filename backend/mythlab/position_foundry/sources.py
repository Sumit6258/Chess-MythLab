# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Position sources: PGN files (plain or zstd-compressed) and FEN lists.

Compressed files are decompressed as a stream. Nothing is ever expanded to
disk, so a multi-gigabyte ``.pgn.zst`` needs a small, constant amount of memory
and no extra storage.

Progress for PGN input is measured in bytes of the file on disk (compressed
bytes for ``.zst``). The number of games is unknown until the end, but the file
size is known, so bytes give a real percentage without a counting pre-pass.
"""

from __future__ import annotations

import hashlib
import io
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess
import chess.pgn
import zstandard

from mythlab.chess.pgn import iter_games
from mythlab.chess.positions import FenError, parse_fen

SUPPORTED_SUFFIXES = (".pgn", ".pgn.zst")
STANDARD_VARIANTS = {"standard", "chess", "from position"}
_HASH_CHUNK = 1024 * 1024


class SourceError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class SourceInfo:
    path: Path
    sha256: str
    size_bytes: int
    compressed: bool

    @property
    def short_id(self) -> str:
        """First 12 hex characters of the SHA-256: stable across renames and machines."""
        return self.sha256[:12]


def check_source_path(path: Path) -> None:
    """Cheap validation used before a job is queued (no hashing)."""
    if not path.is_file():
        raise SourceError(f"{path} does not exist or is not a file.")
    if not path.name.lower().endswith(SUPPORTED_SUFFIXES):
        raise SourceError(f"{path.name}: supported formats are .pgn and .pgn.zst.")


def describe_source(path: Path) -> SourceInfo:
    """Validate a PGN source and fingerprint it with SHA-256.

    The hash identifies the exact input in the dataset manifest. Hashing reads
    the file once, sequentially, which an HDD handles well.
    """
    check_source_path(path)
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_HASH_CHUNK):
            digest.update(chunk)
    return SourceInfo(
        path=path,
        sha256=digest.hexdigest(),
        size_bytes=path.stat().st_size,
        compressed=path.name.lower().endswith(".zst"),
    )


@dataclass(frozen=True, slots=True)
class SourceGame:
    index: int
    game: chess.pgn.Game
    bytes_read: int

    @property
    def is_standard(self) -> bool:
        return self.game.headers.get("Variant", "Standard").lower() in STANDARD_VARIANTS


@dataclass(frozen=True, slots=True)
class ReadLimits:
    """Memory bounds for reading files from untrusted sources (public uploads).

    A Zstandard frame can ask for a huge decompression window, and a file can
    hold one enormous line; either would make a single game exhaust memory
    before the worker's memory check runs. Local files are trusted and read
    without these bounds, as before.
    """

    max_window_size: int = 2**27  # 128 MiB, enough for "zstd --long=27"
    max_line_bytes: int = 1024 * 1024


TRUSTED = ReadLimits(max_window_size=2**31, max_line_bytes=0)


class _LineGuard(io.RawIOBase):
    """Pass bytes through, refusing any line longer than ``max_line`` bytes."""

    def __init__(self, inner: Any, max_line: int) -> None:
        self._inner = inner
        self._max = max_line
        self._since_newline = 0

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:
        data = self._inner.read(len(buffer))
        size = len(data)
        first = data.find(b"\n")
        if first == -1:
            self._since_newline += size
        else:
            if self._since_newline + first > self._max:
                self._fail()
            self._since_newline = size - data.rfind(b"\n") - 1
        if self._since_newline > self._max:
            self._fail()
        buffer[:size] = data
        return size

    def _fail(self) -> None:
        raise SourceError(
            f"The PGN file contains a line longer than {self._max // 1024} KiB, "
            "which is not a valid game record."
        )


def iter_source_games(source: SourceInfo, limits: ReadLimits = TRUSTED) -> Iterator[SourceGame]:
    """Yield games one at a time with the number of file bytes consumed so far.

    python-chess logs every PGN error at ERROR level. During bulk import those
    errors are counted into the dataset manifest instead, so the logger is
    quietened while the file is read and restored afterwards.
    """
    pgn_logger = logging.getLogger("chess.pgn")
    previous_level = pgn_logger.level
    pgn_logger.setLevel(logging.CRITICAL)
    try:
        yield from _iter_games(source, limits)
    finally:
        pgn_logger.setLevel(previous_level)


def _iter_games(source: SourceInfo, limits: ReadLimits) -> Iterator[SourceGame]:
    with source.path.open("rb") as raw:
        # A large window accepts the long-distance mode used by some archives.
        binary: Any = (
            zstandard.ZstdDecompressor(max_window_size=limits.max_window_size).stream_reader(raw)
            if source.compressed
            else raw
        )
        if limits.max_line_bytes:
            binary = io.BufferedReader(_LineGuard(binary, limits.max_line_bytes))
        # errors="replace": real PGN files contain stray bytes in names and
        # comments; one bad byte must not abort a multi-gigabyte import.
        text = io.TextIOWrapper(binary, encoding="utf-8", errors="replace")
        for index, game in enumerate(iter_games(text)):
            # raw.tell() runs slightly ahead of parsing because of buffering;
            # that only affects the progress display, never which games are read.
            yield SourceGame(index=index, game=game, bytes_read=min(raw.tell(), source.size_bytes))


@dataclass(frozen=True, slots=True)
class FenLine:
    line_number: int
    board: chess.Board | None
    error: str | None


def count_fen_lines(text: str) -> int:
    return sum(1 for raw in text.splitlines() if raw.strip() and not raw.strip().startswith("#"))


def parse_fen_lines(text: str, max_lines: int) -> Iterator[FenLine]:
    """Parse one FEN per line; blank lines and ``#`` comments are skipped."""
    count = 0
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        count += 1
        if count > max_lines:
            raise SourceError(
                f"More than {max_lines:,} FEN lines; split the list into several datasets."
            )
        try:
            yield FenLine(number, parse_fen(line), None)
        except FenError as exc:
            detail = "; ".join(p.message for p in exc.problems)
            yield FenLine(number, None, f"{exc} {detail}".strip())
