# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Sampling the start of a PGN stream ends at a game boundary and keeps only valid games."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
import zstandard

from mythlab.cli import main
from mythlab.position_foundry.pgn_sample import iter_game_texts, sample_pgn
from mythlab.position_foundry.sources import SourceError, describe_source, iter_source_games
from tests.conftest import make_settings

GAME = """[Event "Rated Blitz game"]
[Site "https://lichess.org/abc{n}"]
[White "a"]
[Black "b"]
[Result "1-0"]
[UTCDate "2026.11.0{d}"]

1. e4 {{ [%clk 0:03:00] }} e5 2. Nf3 Nc6 3. Bb5 a6 1-0

"""
BROKEN = """[Event "Broken"]
[Result "*"]

1. e4 e5 2. Ke3 Qxz9 *

"""


def stream(n: int, broken_at: int | None = None) -> str:
    parts = []
    for i in range(n):
        parts.append(BROKEN if i == broken_at else GAME.format(n=i, d=(i % 9) + 1))
    return "".join(parts)


def test_split_keeps_original_text() -> None:
    texts = list(iter_game_texts(iter(io.StringIO(stream(3)).readline, "")))
    assert len(texts) == 3
    assert "[%clk 0:03:00]" in texts[0]  # comments survive untouched
    assert all(t.startswith("[Event") for t in texts)


def test_stops_after_n_complete_games(tmp_path: Path) -> None:
    out = tmp_path / "sample.pgn"
    report = sample_pgn(
        io.BytesIO(stream(50).encode()), out, games=10, source_url="https://example.test"
    )
    assert report.games_written == 10 and not report.reached_end_of_input
    assert len(list(iter_source_games(describe_source(out)))) == 10
    assert out.read_text().count("[Event ") == 10
    assert report.first_game["Site"].endswith("abc0") and report.last_game["Site"].endswith("abc9")
    saved = json.loads((tmp_path / "sample.pgn.sample.json").read_text())
    assert (
        saved["output_sha256"] == report.output_sha256
        and saved["source_url"] == "https://example.test"
    )


def test_invalid_games_are_skipped_and_counted(tmp_path: Path) -> None:
    report = sample_pgn(io.BytesIO(stream(6, broken_at=2).encode()), tmp_path / "s.pgn", games=5)
    assert (report.games_written, report.games_skipped) == (5, 1)
    assert report.skipped_reasons == {"parse_error": 1}
    assert "Broken" not in (tmp_path / "s.pgn").read_text()


def test_zstd_input_and_short_input(tmp_path: Path) -> None:
    packed = zstandard.ZstdCompressor().compress(stream(4).encode())
    report = sample_pgn(io.BytesIO(packed), tmp_path / "z.pgn", games=10)
    assert report.compressed_input and report.games_written == 4 and report.reached_end_of_input


def test_truncated_stream_never_yields_half_a_game(tmp_path: Path) -> None:
    text = stream(5)
    cut = text[: text.index("2. Nf3", text.index("abc4"))]  # the fifth game is cut mid-movetext
    report = sample_pgn(io.BytesIO(cut.encode()), tmp_path / "t.pgn", games=10)
    assert report.games_written == 4 and report.skipped_reasons == {"incomplete": 1}
    assert len(list(iter_source_games(describe_source(tmp_path / "t.pgn")))) == report.games_written


def test_nothing_valid_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(SourceError, match="No valid games"):
        sample_pgn(io.BytesIO(b"hello\nworld\n"), tmp_path / "x.pgn", games=3)
    assert not list(tmp_path.glob("x.pgn*"))


def test_cli(tmp_path: Path) -> None:
    source = tmp_path / "in.pgn"
    source.write_text(stream(8))
    out = tmp_path / "out.pgn"
    assert (
        main(
            ["pgn", "sample", "--games", "3", "--input", str(source), "--output", str(out)],
            make_settings(tmp_path),
        )
        == 0
    )
    assert out.read_text().count("[Event ") == 3
