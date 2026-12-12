# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""The dataset generation job.

Every dataset kind is a stream of numbered *units*: games for PGN and random
play, lines for FEN lists, parent rows for transforms. Each unit yields zero or
more position records. The checkpoint stores how many units are fully
reflected in the part files on disk and is saved immediately after each part
flush::

    process units ... buffer fills ... flush part ... save checkpoint ... continue

Whatever stops the worker (cancel, shutdown, memory ceiling, crash), a resumed
run reopens the folder, reloads the IDs already written and restarts at the
last checkpoint. Units between the checkpoint and the stop are processed again;
they are deterministic, so they produce the same positions, and deduplication
drops those already written. The finished dataset is identical to an
uninterrupted run, which the test suite verifies for both a cancel and a crash.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess

from mythlab.chess.features import FEATURE_VERSION
from mythlab.config import Settings
from mythlab.database import make_engine, make_session_factory, session_scope
from mythlab.database.models import DatasetRecord
from mythlab.jobs.queue import now
from mythlab.jobs.worker import JobCancelledError, JobContext, JobInterruptedError, register
from mythlab.position_foundry.params import (
    MAX_FEN_LINES,
    AnyParams,
    FenListParams,
    PgnParams,
    RandomParams,
    TransformParams,
)
from mythlab.position_foundry.quality import QUALITY_VERSION, QUIET_VERSION
from mythlab.position_foundry.reader import iter_rows, query_positions
from mythlab.position_foundry.records import SCHEMA_VERSION, build_record
from mythlab.position_foundry.sampling import SamplingPolicy, choose_plies, game_rng
from mythlab.position_foundry.service import (
    FEN_INPUT_NAME,
    JOB_TYPE,
    dataset_dir_or_raise,
    folder_size,
    stored_params,
)
from mythlab.position_foundry.sources import (
    TRUSTED,
    ReadLimits,
    describe_source,
    iter_source_games,
    parse_fen_lines,
)
from mythlab.position_foundry.transforms import derive_record
from mythlab.position_foundry.writer import DatasetWriter, list_parts
from mythlab.provenance import ownership_block, run_fingerprint
from mythlab.storage.atomic import write_json_atomic

Record = dict[str, Any]
MAX_LISTED_REJECTIONS = 100


@dataclass(frozen=True, slots=True)
class Unit:
    index: int
    records: list[Record]
    progress: int  # in the producer's progress unit (bytes, games, lines or rows)


@dataclass
class Producer:
    units: Iterator[Unit]
    total: int | None
    unit_name: str


# ------------------------------------------------------------------ producers


def _pgn(
    params: PgnParams, stats: dict[str, Any], start: int, limits: ReadLimits = TRUSTED
) -> Producer:
    if params.path is None:  # the service always resolves uploads to a path
        raise RuntimeError("The PGN source has no stored file path.")
    source = describe_source(Path(params.path))
    stats["input"] = {
        "file": source.path.name,
        "sha256": source.sha256,
        "size_bytes": source.size_bytes,
        "compressed": source.compressed,
    }
    policy = SamplingPolicy(
        params.skip_opening_plies, params.max_per_game, params.min_gap_plies, params.seed
    )

    def units() -> Iterator[Unit]:
        for item in iter_source_games(source, limits):
            if params.max_games is not None and item.index >= params.max_games:
                return
            if item.index < start:
                yield Unit(item.index, [], item.bytes_read)  # parsed only to advance the stream
                continue
            if not item.is_standard:
                stats["games_skipped_variant"] = stats.get("games_skipped_variant", 0) + 1
                yield Unit(item.index, [], item.bytes_read)
                continue
            game_id = f"{source.short_id}:{item.index}"
            board = item.game.board()
            moves = list(item.game.mainline_moves())
            if item.game.errors:
                stats["games_with_errors"] = stats.get("games_with_errors", 0) + 1
            wanted = set(choose_plies(len(moves), game_id, policy))
            records: list[Record] = []
            for ply, move in enumerate(moves, start=1):
                board.push(move)
                if ply in wanted:
                    records.append(
                        build_record(
                            board,
                            origin="game_derived",
                            source=f"pgn:{source.short_id}",
                            generation_method="pgn_sampler_v1",
                            seed=params.seed,
                            group_id=game_id,
                            source_game_id=game_id,
                            source_ply=ply,
                        )
                    )
            yield Unit(item.index, records, item.bytes_read)

    return Producer(units(), source.size_bytes, "bytes")


def _random(params: RandomParams, start: int) -> Producer:
    policy = SamplingPolicy(
        skip_opening_plies=0, max_per_game=params.max_per_game, min_gap_plies=2, seed=params.seed
    )

    def units() -> Iterator[Unit]:
        for index in range(start, params.games):
            game_id = f"rnd:{params.seed}:{index}"
            rng = game_rng(params.seed, game_id)
            board = chess.Board()
            history: list[chess.Board] = []
            for _ in range(rng.randint(params.min_plies, params.max_plies)):
                legal = list(board.legal_moves)
                if not legal:
                    break
                board.push(rng.choice(legal))
                history.append(board.copy(stack=False))
            records = [
                build_record(
                    history[ply - 1],
                    origin="random_legal",
                    source="generator:random_play_v1",
                    generation_method="random_play_v1",
                    seed=params.seed,
                    group_id=game_id,
                    source_game_id=game_id,
                    source_ply=ply,
                )
                for ply in choose_plies(len(history), game_id, policy)
            ]
            yield Unit(index, records, index + 1)

    return Producer(units(), params.games, "games")


def _fen_list(folder: Path, stats: dict[str, Any], start: int) -> Producer:
    text = (folder / FEN_INPUT_NAME).read_text(encoding="utf-8")
    stats["input"] = {"file": FEN_INPUT_NAME, "sha256": hashlib.sha256(text.encode()).hexdigest()}
    lines = list(parse_fen_lines(text, MAX_FEN_LINES))

    def units() -> Iterator[Unit]:
        for index, line in enumerate(lines):
            if index < start:
                continue
            if line.board is None:
                rejected: list[str] = stats.setdefault("rejected_lines", [])
                if len(rejected) < MAX_LISTED_REJECTIONS:
                    rejected.append(f"line {line.line_number}: {line.error}")
                stats["rejected_count"] = stats.get("rejected_count", 0) + 1
                yield Unit(index, [], index + 1)
                continue
            # Each imported FEN is its own leakage group.
            record = build_record(
                line.board,
                origin="imported_fen",
                source=f"fen_list:line{line.line_number}",
                generation_method="fen_import_v1",
                seed=0,
                group_id=f"fen:{line.line_number}",
            )
            yield Unit(index, [record], index + 1)

    return Producer(units(), len(lines), "lines")


def _transform(
    params: TransformParams, settings: Settings, stats: dict[str, Any], start: int
) -> Producer:
    factory = make_session_factory(make_engine(settings))
    with factory() as session:
        parent = session.get(DatasetRecord, params.source_dataset_id)
        if parent is None:
            raise RuntimeError(f"Source dataset {params.source_dataset_id} no longer exists.")
        parent_dir = dataset_dir_or_raise(settings, parent)
    flt = params.filters.to_filter()
    total = query_positions(parent_dir, flt, limit=1).matching
    stats["input"] = {"source_dataset_id": params.source_dataset_id, "transform": params.transform}
    columns = ["position_id", "fen", "group_id", "source_game_id", "source_ply"]

    def units() -> Iterator[Unit]:
        index = 0
        for batch in iter_rows(parent_dir, flt, columns):
            for row in batch:
                if index >= start:
                    child = derive_record(
                        row,
                        params.transform,
                        seed=params.seed,
                        source=f"dataset:{params.source_dataset_id}",
                    )
                    if child is None:
                        stats["invalid_results"] = stats.get("invalid_results", 0) + 1
                    yield Unit(index, [child] if child else [], index + 1)
                index += 1

    return Producer(units(), total, "rows")


def _producer(
    params: AnyParams, settings: Settings, folder: Path, stats: dict[str, Any], start: int
) -> Producer:
    match params:
        case PgnParams():
            # Uploaded files on the public server are untrusted input.
            limits = ReadLimits() if settings.is_public and params.upload_id else TRUSTED
            return _pgn(params, stats, start, limits)
        case RandomParams():
            return _random(params, start)
        case FenListParams():
            return _fen_list(folder, stats, start)
        case TransformParams():
            return _transform(params, settings, stats, start)


# ------------------------------------------------------------------ manifest


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def write_manifest(
    folder: Path,
    dataset: DatasetRecord,
    *,
    params: AnyParams,
    writer: DatasetWriter,
    stats: dict[str, Any],
    units: int,
) -> dict[str, Any]:
    manifest = {
        "dataset_id": dataset.id,
        "name": dataset.name,
        "kind": dataset.kind,
        "parent_dataset_id": dataset.parent_dataset_id,
        "created_at": dataset.created_at.isoformat(timespec="seconds"),
        "completed_at": now().isoformat(timespec="seconds"),
        "params": params.model_dump(mode="json"),
        "seed": dataset.seed,
        "units_processed": units,
        "rows": writer.rows_written,
        "duplicates_skipped": writer.duplicates_skipped,
        "parts": [
            {"file": p.name, "bytes": p.stat().st_size, "sha256": _sha256(p)}
            for p in list_parts(folder)
        ],
        "stats": stats,
        "versions": {
            "schema": SCHEMA_VERSION,
            "features": FEATURE_VERSION,
            "quality": QUALITY_VERSION,
            "quiet_test": QUIET_VERSION,
        },
        "fingerprint": run_fingerprint(),
        "ownership": ownership_block(),
    }
    write_json_atomic(folder / "manifest.json", manifest)
    return manifest


# ------------------------------------------------------------------ handler


@register(JOB_TYPE)
def generate_dataset(
    ctx: JobContext, payload: dict[str, Any], settings: Settings
) -> dict[str, Any]:
    factory = make_session_factory(make_engine(settings))
    with session_scope(factory) as session:
        dataset = session.get(DatasetRecord, payload["dataset_id"])
        if dataset is None:
            raise RuntimeError(f"Dataset {payload['dataset_id']} not found.")
        folder = dataset_dir_or_raise(settings, dataset)
        params = stored_params(dataset)
        dataset.status = "building"
        dataset.updated_at = now()
        session.flush()
        session.expunge(dataset)

    writer = DatasetWriter(folder, part_rows=params.part_rows)
    start = int(ctx.checkpoint.get("units_done", 0))
    stats: dict[str, Any] = dict(ctx.checkpoint.get("stats", {}))
    producer = _producer(params, settings, folder, stats, start)
    done = start

    def checkpoint() -> None:
        ctx.save_checkpoint({"units_done": done, "rows": writer.rows_written, "stats": stats})

    def finish(status: str) -> None:
        with session_scope(factory) as session:
            row = session.get(DatasetRecord, dataset.id)
            assert row is not None
            row.status = status
            row.row_count = writer.rows_written
            row.size_bytes = folder_size(folder)
            row.updated_at = now()

    def note() -> str:
        return f"{writer.rows_total:,} positions, {writer.duplicates_skipped:,} duplicates skipped"

    try:
        for unit in producer.units:
            for record in unit.records:
                writer.add(record)
            done = unit.index + 1
            if writer.buffer_full:
                writer.flush()
                checkpoint()
            ctx.progress(unit.progress, producer.total, unit=producer.unit_name, note=note())
            ctx.check_stop()
    except (JobCancelledError, JobInterruptedError) as stop:
        writer.flush()
        checkpoint()
        finish("cancelled" if isinstance(stop, JobCancelledError) else "interrupted")
        raise
    except BaseException:
        finish("failed")
        raise

    writer.flush()
    checkpoint()
    manifest = write_manifest(
        folder, dataset, params=params, writer=writer, stats=stats, units=done
    )
    finish("available")
    final = producer.total if producer.total is not None else done
    ctx.progress(final, final, unit=producer.unit_name, note=note(), force=True)
    return {
        "dataset_id": dataset.id,
        "rows": writer.rows_written,
        "units": done,
        "duplicates_skipped": writer.duplicates_skipped,
        "parts": len(manifest["parts"]),
        "peak_rss_mb": round(ctx.peak_rss_mb, 1),
    }
