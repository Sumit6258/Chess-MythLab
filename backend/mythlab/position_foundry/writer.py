# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Buffered, deduplicating, resumable Parquet writer.

* Rows are buffered up to ``part_rows`` and written as one Parquet part through
  the atomic writer, so a part file is either complete or absent.
* Duplicate positions (same position ID) are skipped across the whole dataset.
  The seen-set holds 64-bit integers, roughly 100 bytes per entry in CPython:
  one million positions cost about 100 MB, inside the worker's memory budget.
* ``row_id`` is a dataset-wide sequence number. Parts are written in order, so
  it is a stable key for keyset pagination with no sorting.
* Opening an existing folder reloads IDs and the row count from its parts.
  That is what lets an interrupted run continue without duplicates.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import polars as pl

from mythlab.position_foundry.records import SCHEMA
from mythlab.storage.atomic import atomic_writer

PART_PATTERN = re.compile(r"^part-(\d{4})\.parquet$")
DEFAULT_PART_ROWS = 50_000
ROW_GROUP_ROWS = 50_000


def position_key_int(position_id: str) -> int:
    """``pos_`` + 16 hex characters -> a 64-bit integer for compact set storage."""
    return int(position_id[4:], 16)


def list_parts(dataset_dir: Path) -> list[Path]:
    if not dataset_dir.is_dir():
        return []
    return sorted(p for p in dataset_dir.iterdir() if PART_PATTERN.match(p.name))


class DatasetWriter:
    def __init__(self, dataset_dir: Path, *, part_rows: int = DEFAULT_PART_ROWS) -> None:
        if part_rows < 1:
            raise ValueError("part_rows must be positive")
        self.dataset_dir = dataset_dir
        self.part_rows = part_rows
        dataset_dir.mkdir(parents=True, exist_ok=True)
        self._buffer: list[dict[str, Any]] = []
        self._seen: set[int] = set()
        self.rows_written = 0
        self.duplicates_skipped = 0
        self.parts: list[Path] = list_parts(dataset_dir)
        for part in self.parts:
            ids = pl.read_parquet(part, columns=["position_id"])["position_id"]
            self._seen.update(position_key_int(pid) for pid in ids)
            self.rows_written += len(ids)

    @property
    def rows_total(self) -> int:
        return self.rows_written + len(self._buffer)

    @property
    def buffer_full(self) -> bool:
        return len(self._buffer) >= self.part_rows

    def add(self, record: dict[str, Any]) -> bool:
        """Buffer a record. Returns False if the position is already in the dataset."""
        key = position_key_int(record["position_id"])
        if key in self._seen:
            self.duplicates_skipped += 1
            return False
        self._seen.add(key)
        self._buffer.append({"row_id": self.rows_total + 1, **record})
        return True

    def flush(self) -> Path | None:
        """Write the buffer as the next part file. No-op when the buffer is empty."""
        if not self._buffer:
            return None
        path = self.dataset_dir / f"part-{len(self.parts):04d}.parquet"
        frame = pl.DataFrame(self._buffer, schema=SCHEMA)
        with atomic_writer(path) as handle:
            frame.write_parquet(handle, compression="zstd", row_group_size=ROW_GROUP_ROWS)
        self.parts.append(path)
        self.rows_written += len(self._buffer)
        self._buffer.clear()
        return path
