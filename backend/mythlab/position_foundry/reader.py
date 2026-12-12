# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Query, summarise and export position datasets without loading them whole.

Polars ``scan_parquet`` builds a lazy query plan: filters are pushed down into
the Parquet reader, and only matching rows of the requested columns are
materialised. Pagination is keyset-based ("rows after row_id N"), which stays
fast on the last page because earlier rows are never counted or skipped.
"""

from __future__ import annotations

import csv
import io
import math
from collections.abc import Iterator
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, Literal

import polars as pl

from mythlab.position_foundry.writer import list_parts

MAX_PAGE = 200
EXPORT_BATCH = 10_000
MAX_EXPORT_ROWS = 1_000_000

LIST_COLUMNS = [
    "row_id",
    "position_id",
    "fen",
    "side_to_move",
    "origin",
    "source_game_id",
    "source_ply",
    "transform",
    "material_signature",
    "material_balance_cp",
    "phase",
    "openness_index",
    "bishop_pair_w",
    "bishop_pair_b",
    "passed_pawns_w",
    "passed_pawns_b",
    "is_quiet",
    "in_check",
    "quality_score",
    "quality_flags",
]

EXPORT_COLUMNS = [
    "position_id",
    "fen",
    "origin",
    "source_game_id",
    "source_ply",
    "material_signature",
    "material_balance_cp",
    "phase",
    "openness_index",
    "is_quiet",
    "quality_score",
]

BishopPair = Literal["white", "black", "either", "both", "none"]


@dataclass(frozen=True, slots=True)
class PositionFilter:
    origin: str | None = None
    side_to_move: Literal["w", "b"] | None = None
    phase_min: float | None = None
    phase_max: float | None = None
    openness_min: float | None = None
    openness_max: float | None = None
    balance_min: int | None = None
    balance_max: int | None = None
    material_signature: str | None = None
    quiet_only: bool = False
    exclude_check: bool = False
    bishop_pair: BishopPair | None = None
    passed_pawns_min: int | None = None
    quality_min: float | None = None

    def is_empty(self) -> bool:
        return all(getattr(self, f.name) in (None, False) for f in fields(self))

    def expression(self) -> pl.Expr:  # noqa: PLR0912 - one branch per optional filter
        col = pl.col
        expr = pl.lit(value=True)
        if self.origin:
            expr &= col("origin") == self.origin
        if self.side_to_move:
            expr &= col("side_to_move") == self.side_to_move
        if self.phase_min is not None:
            expr &= col("phase") >= self.phase_min
        if self.phase_max is not None:
            expr &= col("phase") <= self.phase_max
        if self.openness_min is not None:
            expr &= col("openness_index") >= self.openness_min
        if self.openness_max is not None:
            expr &= col("openness_index") <= self.openness_max
        if self.balance_min is not None:
            expr &= col("material_balance_cp") >= self.balance_min
        if self.balance_max is not None:
            expr &= col("material_balance_cp") <= self.balance_max
        if self.material_signature:
            expr &= col("material_signature") == self.material_signature.strip().upper()
        if self.quiet_only:
            expr &= col("is_quiet")
        if self.exclude_check:
            expr &= ~col("in_check")
        if self.passed_pawns_min is not None:
            expr &= (col("passed_pawns_w") + col("passed_pawns_b")) >= self.passed_pawns_min
        if self.quality_min is not None:
            expr &= col("quality_score") >= self.quality_min
        pair_w, pair_b = col("bishop_pair_w"), col("bishop_pair_b")
        match self.bishop_pair:
            case "white":
                expr &= pair_w
            case "black":
                expr &= pair_b
            case "either":
                expr &= pair_w | pair_b
            case "both":
                expr &= pair_w & pair_b
            case "none":
                expr &= ~pair_w & ~pair_b
            case None:
                pass
        return expr


@dataclass(frozen=True, slots=True)
class PositionPage:
    rows: list[dict[str, Any]]
    next_after: int | None
    matching: int


def scan(dataset_dir: Path) -> pl.LazyFrame | None:
    parts = list_parts(dataset_dir)
    return pl.scan_parquet(parts) if parts else None


def query_positions(
    dataset_dir: Path, flt: PositionFilter, *, after: int = 0, limit: int = 50
) -> PositionPage:
    limit = max(1, min(limit, MAX_PAGE))
    lazy = scan(dataset_dir)
    if lazy is None:
        return PositionPage(rows=[], next_after=None, matching=0)
    filtered = lazy.filter(flt.expression())
    matching = int(filtered.select(pl.len()).collect().item())
    # Fetch one row more than asked: its presence tells whether a next page exists.
    page = filtered.filter(pl.col("row_id") > after).select(LIST_COLUMNS).head(limit + 1).collect()
    rows = page.head(limit).to_dicts()
    next_after = int(rows[-1]["row_id"]) if len(page) > limit and rows else None
    return PositionPage(rows=rows, next_after=next_after, matching=matching)


def get_position(dataset_dir: Path, position_id: str) -> dict[str, Any] | None:
    lazy = scan(dataset_dir)
    if lazy is None:
        return None
    found = lazy.filter(pl.col("position_id") == position_id).drop("bitboards").head(1).collect()
    return found.to_dicts()[0] if len(found) else None


def iter_rows(
    dataset_dir: Path, flt: PositionFilter, columns: list[str], batch: int = EXPORT_BATCH
) -> Iterator[list[dict[str, Any]]]:
    """Yield filtered rows in batches, in row_id order, with bounded memory."""
    lazy = scan(dataset_dir)
    if lazy is None:
        return
    after = 0
    base = lazy.filter(flt.expression())
    while True:
        chunk = (
            base.filter(pl.col("row_id") > after).select(["row_id", *columns]).head(batch).collect()
        )
        if chunk.is_empty():
            return
        after = int(chunk["row_id"][-1])
        yield chunk.drop("row_id").to_dicts()


def export_lines(
    dataset_dir: Path, flt: PositionFilter, fmt: Literal["fen", "csv"], limit: int
) -> Iterator[str]:
    """Stream a filtered subset as FEN lines or CSV, batch by batch."""
    limit = max(1, min(limit, MAX_EXPORT_ROWS))
    written = 0
    if fmt == "csv":
        yield ",".join(EXPORT_COLUMNS) + "\n"
    for rows in iter_rows(dataset_dir, flt, EXPORT_COLUMNS if fmt == "csv" else ["fen"]):
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        for row in rows:
            if written >= limit:
                break
            if fmt == "fen":
                buffer.write(row["fen"] + "\n")
            else:
                writer.writerow(row[c] for c in EXPORT_COLUMNS)
            written += 1
        yield buffer.getvalue()
        if written >= limit:
            return


# ------------------------------------------------------------------ diversity statistics


def _histogram(
    lazy: pl.LazyFrame, column: str, bins: int, lo: float, hi: float
) -> list[dict[str, float]]:
    width = (hi - lo) / bins
    counts = (
        lazy.select(
            ((pl.col(column).cast(pl.Float64) - lo) / width)
            .floor()
            .clip(0, bins - 1)
            .cast(pl.Int32)
            .alias("bin")
        )
        .group_by("bin")
        .len()
        .collect()
    )
    by_bin = dict(zip(counts["bin"].to_list(), counts["len"].to_list(), strict=True))
    return [
        {
            "lo": round(lo + i * width, 4),
            "hi": round(lo + (i + 1) * width, 4),
            "count": int(by_bin.get(i, 0)),
        }
        for i in range(bins)
    ]


def dataset_stats(dataset_dir: Path, top: int = 10) -> dict[str, Any]:
    """Diversity statistics, computed lazily.

    * Histograms of phase, openness, quality and material balance.
    * Material-signature diversity: the number of distinct signatures and the
      normalised Shannon entropy H / log(k) of their distribution (1 means every
      signature is equally common; values near 0 mean one signature dominates).
    * Positions per game (group), which shows how evenly sources contribute.
    """
    lazy = scan(dataset_dir)
    if lazy is None:
        return {"rows": 0}
    overview = (
        lazy.select(
            pl.len().alias("rows"),
            pl.col("is_quiet").mean().alias("quiet_share"),
            pl.col("in_check").mean().alias("check_share"),
            pl.col("quality_score").mean().alias("mean_quality"),
            pl.col("phase").mean().alias("mean_phase"),
            pl.col("openness_index").mean().alias("mean_openness"),
            pl.col("group_id").n_unique().alias("groups"),
            pl.col("material_signature").n_unique().alias("distinct_signatures"),
            (pl.col("side_to_move") == "w").mean().alias("white_to_move_share"),
        )
        .collect()
        .to_dicts()[0]
    )

    signatures = lazy.group_by("material_signature").len().sort("len", descending=True).collect()
    counts = signatures["len"].to_list()
    total = sum(counts)
    entropy = -sum((c / total) * math.log(c / total) for c in counts)
    k = len(counts)
    per_group = (
        lazy.group_by("group_id")
        .len()
        .select(pl.col("len").mean().alias("mean"), pl.col("len").max().alias("max"))
        .collect()
        .to_dicts()[0]
    )
    flags = (
        lazy.select(pl.col("quality_flags").explode().drop_nulls())
        .group_by("quality_flags")
        .len()
        .sort("len", descending=True)
        .collect()
    )
    origins = lazy.group_by("origin").len().sort("len", descending=True).collect()

    def rnd(value: Any) -> Any:
        return round(value, 4) if isinstance(value, float) else value

    return {
        **{key: rnd(value) for key, value in overview.items()},
        "signature_entropy": round(entropy / math.log(k), 4) if k > 1 else 0.0,
        "top_signatures": [
            {"signature": s, "count": int(c), "share": round(c / total, 4)}
            for s, c in zip(signatures["material_signature"].head(top), counts[:top], strict=True)
        ],
        "positions_per_group": {"mean": rnd(per_group["mean"]), "max": per_group["max"]},
        "quality_flags": dict(
            zip(flags["quality_flags"].to_list(), map(int, flags["len"].to_list()), strict=True)
        ),
        "origins": dict(
            zip(origins["origin"].to_list(), map(int, origins["len"].to_list()), strict=True)
        ),
        "histograms": {
            "phase": _histogram(lazy, "phase", 10, 0.0, 1.0),
            "openness_index": _histogram(lazy, "openness_index", 10, 0.0, 1.0),
            "quality_score": _histogram(lazy, "quality_score", 10, 0.0, 1.0),
            "material_balance_cp": _histogram(lazy, "material_balance_cp", 12, -1200.0, 1200.0),
        },
    }
