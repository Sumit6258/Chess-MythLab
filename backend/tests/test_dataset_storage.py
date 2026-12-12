# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Parquet writer, reader, statistics and export."""

from __future__ import annotations

import csv
import io
import random
from pathlib import Path
from typing import Any

import chess
import polars as pl
import pytest

from mythlab.position_foundry.reader import (
    PositionFilter,
    dataset_stats,
    export_lines,
    get_position,
    iter_rows,
    query_positions,
)
from mythlab.position_foundry.records import build_record
from mythlab.position_foundry.writer import DatasetWriter, list_parts


def record(board: chess.Board, group: str = "g") -> dict[str, Any]:
    return build_record(
        board, origin="game_derived", source="t", generation_method="t", seed=0, group_id=group
    )


def random_boards(n: int, seed: int) -> list[chess.Board]:
    rng = random.Random(seed)
    boards: list[chess.Board] = []
    while len(boards) < n:
        board = chess.Board()
        for _ in range(rng.randint(2, 70)):
            moves = list(board.legal_moves)
            if not moves:
                break
            board.push(rng.choice(moves))
        boards.append(board.copy(stack=False))
    return boards


def build(folder: Path, boards: list[chess.Board], part_rows: int) -> DatasetWriter:
    writer = DatasetWriter(folder, part_rows=part_rows)
    for i, board in enumerate(boards):
        writer.add(record(board, group=f"g{i % 37}"))
        if writer.buffer_full:
            writer.flush()
    writer.flush()
    return writer


@pytest.fixture(scope="module")
def dataset(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, int]:
    folder = tmp_path_factory.mktemp("dataset")
    writer = build(folder, random_boards(300, seed=5), part_rows=70)
    return folder, writer.rows_written


class TestWriter:
    def test_parts_dedupe_and_reopen(self, tmp_path: Path) -> None:
        boards = random_boards(250, seed=1)
        writer = build(tmp_path, boards, part_rows=100)
        unique = len({record(b)["position_id"] for b in boards})
        assert writer.rows_written == unique
        assert writer.duplicates_skipped == len(boards) - unique
        assert len(list_parts(tmp_path)) == -(-unique // 100)
        assert not list(tmp_path.glob("*.partial"))
        reopened = DatasetWriter(tmp_path, part_rows=100)
        assert reopened.rows_written == unique
        assert not reopened.add(record(boards[0]))

    def test_schema_is_identical_across_parts_with_null_columns(self, tmp_path: Path) -> None:
        writer = DatasetWriter(tmp_path, part_rows=1)
        writer.add(
            build_record(
                chess.Board(),
                origin="game_derived",
                source="t",
                generation_method="t",
                seed=0,
                group_id="a",
                source_ply=4,
            )
        )
        writer.flush()
        writer.add(
            build_record(
                chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1"),
                origin="imported_fen",
                source="t",
                generation_method="t",
                seed=0,
                group_id="b",
            )
        )
        writer.flush()
        frame = pl.scan_parquet(list_parts(tmp_path)).collect()  # raises if part schemas differ
        assert frame["source_ply"].to_list() == [4, None]
        assert frame["row_id"].to_list() == [1, 2]

    def test_rejects_bad_part_size(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="positive"):
            DatasetWriter(tmp_path, part_rows=0)


class TestReader:
    def test_keyset_pagination_visits_every_row_once(self, dataset: tuple[Path, int]) -> None:
        folder, rows = dataset
        seen: list[str] = []
        after = 0
        while True:
            page = query_positions(folder, PositionFilter(), after=after, limit=37)
            seen.extend(r["position_id"] for r in page.rows)
            if page.next_after is None:
                break
            after = page.next_after
        assert len(seen) == len(set(seen)) == rows

    @pytest.mark.parametrize(
        ("flt", "polars_expr"),
        [
            (
                PositionFilter(quiet_only=True, exclude_check=True),
                pl.col("is_quiet") & ~pl.col("in_check"),
            ),
            (
                PositionFilter(bishop_pair="both", phase_min=0.5),
                pl.col("bishop_pair_w") & pl.col("bishop_pair_b") & (pl.col("phase") >= 0.5),
            ),
            (
                PositionFilter(side_to_move="b", balance_min=-100, balance_max=100),
                (pl.col("side_to_move") == "b")
                & pl.col("material_balance_cp").is_between(-100, 100),
            ),
            (
                PositionFilter(passed_pawns_min=1),
                (pl.col("passed_pawns_w") + pl.col("passed_pawns_b")) >= 1,
            ),
            (
                PositionFilter(material_signature="kqrrbbnnpppppppp-kqrrbbnnpppppppp"),
                pl.col("material_signature") == "KQRRBBNNPPPPPPPP-KQRRBBNNPPPPPPPP",
            ),
        ],
    )
    def test_filters_match_an_independent_polars_query(
        self, dataset: tuple[Path, int], flt: PositionFilter, polars_expr: pl.Expr
    ) -> None:
        folder, _ = dataset
        expected = pl.read_parquet(list_parts(folder)).filter(polars_expr).height
        assert query_positions(folder, flt, limit=200).matching == expected

    def test_get_position(self, dataset: tuple[Path, int]) -> None:
        folder, _ = dataset
        pid = query_positions(folder, PositionFilter(), limit=1).rows[0]["position_id"]
        found = get_position(folder, pid)
        assert found is not None and found["position_id"] == pid and "bitboards" not in found
        assert get_position(folder, "pos_0000000000000000") is None

    def test_iter_rows_streams_everything_in_order(self, dataset: tuple[Path, int]) -> None:
        folder, rows = dataset
        batches = list(iter_rows(folder, PositionFilter(), ["position_id"], batch=50))
        assert sum(len(b) for b in batches) == rows
        assert max(len(b) for b in batches) == 50

    def test_empty_dataset(self, tmp_path: Path) -> None:
        assert query_positions(tmp_path, PositionFilter()).rows == []
        assert dataset_stats(tmp_path) == {"rows": 0}
        assert PositionFilter().is_empty()


class TestStatsAndExport:
    def test_stats(self, dataset: tuple[Path, int]) -> None:
        folder, rows = dataset
        stats = dataset_stats(folder)
        assert stats["rows"] == rows
        assert stats["groups"] == 37
        assert 0 <= stats["signature_entropy"] <= 1
        assert sum(b["count"] for b in stats["histograms"]["phase"]) == rows
        assert sum(b["count"] for b in stats["histograms"]["material_balance_cp"]) == rows
        assert stats["top_signatures"][0]["count"] >= stats["top_signatures"][-1]["count"]
        assert stats["origins"] == {"game_derived": rows}

    def test_fen_export_respects_filter_and_limit(self, dataset: tuple[Path, int]) -> None:
        folder, _ = dataset
        lines = "".join(
            export_lines(folder, PositionFilter(quiet_only=True), "fen", 10)
        ).splitlines()
        assert len(lines) == 10
        assert all(chess.Board(line).is_valid() for line in lines)

    def test_csv_export(self, dataset: tuple[Path, int]) -> None:
        folder, rows = dataset
        text = "".join(export_lines(folder, PositionFilter(), "csv", 1_000_000))
        parsed = list(csv.DictReader(io.StringIO(text)))
        assert len(parsed) == rows
        assert parsed[0]["fen"] and parsed[0]["position_id"].startswith("pos_")
