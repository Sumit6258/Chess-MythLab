# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Take the first N complete games from a PGN stream, without reading the rest.

Used to build the curated public dataset from one monthly Lichess file
(tens of gigabytes compressed) by streaming only its beginning:

    curl -L <url> | mythlab pgn sample --games 25000 --output sample.pgn

Rules:

* The output ends at a game boundary. A game is the run of lines from its first
  tag line to the line before the next game's first tag line; the next game
  starts at a tag line that follows a blank line after movetext.
* A game is written only if it has tags, ends with a termination marker
  (``1-0``, ``0-1``, ``1/2-1/2`` or ``*``; a stream cut mid-game has none),
  parses with python-chess without errors and has at least one move. Other
  games are skipped and counted by reason, never repaired; the original bytes
  of valid games are written unchanged.
* Input may be plain PGN or Zstandard-compressed PGN (detected by its magic
  number), from a file or standard input. Lines longer than 1 MiB stop the run.
* The output is written to a ``.partial.pgn`` file, re-read to confirm it holds
  exactly the reported number of games, then renamed. A JSON report beside it
  records counts, the output's SHA-256 and the first and last games' headers,
  for the dataset's provenance record.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, BinaryIO, cast

import chess.pgn
import zstandard

from mythlab.position_foundry.sources import SourceError, describe_source, iter_source_games

ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"
MAX_LINE_BYTES = 1024 * 1024
HEADER_KEYS = ("Event", "Site", "Date", "UTCDate", "White", "Black")


@dataclass
class SampleReport:
    games_written: int
    games_skipped: int  # total; reasons in ``skipped_reasons``
    games_requested: int
    output_bytes: int
    output_sha256: str
    compressed_input: bool
    reached_end_of_input: bool
    skipped_reasons: dict[str, int] = field(default_factory=dict)
    first_game: dict[str, str] = field(default_factory=dict)
    last_game: dict[str, str] = field(default_factory=dict)
    source_url: str | None = None
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))


def _text_stream(raw: BinaryIO) -> tuple[io.TextIOWrapper, bool]:
    buffered: Any = raw if isinstance(raw, io.BufferedReader) else io.BufferedReader(cast(Any, raw))
    head = buffered.peek(4)[:4]
    compressed = head == ZSTD_MAGIC
    binary: Any = (
        zstandard.ZstdDecompressor(max_window_size=2**31).stream_reader(buffered)
        if compressed
        else buffered
    )
    return io.TextIOWrapper(binary, encoding="utf-8", errors="replace", newline=""), compressed


def iter_game_texts(lines: Iterator[str]) -> Iterator[str]:
    """Split a PGN text stream into the original text of each game."""
    current: list[str] = []
    seen_movetext = False
    previous_blank = True
    for line in lines:
        if len(line) > MAX_LINE_BYTES:
            raise SourceError("The PGN stream contains a line longer than 1 MiB.")
        stripped = line.strip()
        is_tag = stripped.startswith("[")
        if is_tag and previous_blank and seen_movetext and current:
            yield "".join(current)
            current, seen_movetext = [], False
        current.append(line)
        if stripped and not is_tag and not stripped.startswith("%"):
            seen_movetext = True
        previous_blank = not stripped
    if current and any(part.strip() for part in current):
        yield "".join(current)


def _headers(game: chess.pgn.Game) -> dict[str, str]:
    return {key: game.headers[key] for key in HEADER_KEYS if key in game.headers}


TERMINATIONS = ("1-0", "0-1", "1/2-1/2", "*")


def _parse(text: str) -> tuple[chess.pgn.Game | None, str]:
    """The parsed game, or None and the reason it is not a complete, valid game."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines or not lines[0].startswith("["):
        return None, "no_tags"
    movetext = [line for line in lines if not line.startswith("[")]
    # A complete game ends with its termination marker; a stream cut mid-game does not.
    if not movetext or movetext[-1].split()[-1] not in TERMINATIONS:
        return None, "incomplete"
    game = chess.pgn.read_game(io.StringIO(text))
    if game is None or game.errors:
        return None, "parse_error"
    if game.next() is None:
        return None, "no_moves"
    return game, ""


def sample_pgn(
    source: BinaryIO, output: Path, *, games: int, source_url: str | None = None
) -> SampleReport:
    if games < 1:
        raise SourceError("Ask for at least one game.")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Ends in .pgn so the read-back check can open it; never mistaken for a finished sample.
    partial = output.with_name(output.name + ".partial.pgn")
    text, compressed = _text_stream(source)
    written = 0
    reasons: dict[str, int] = {}
    first: dict[str, str] = {}
    last: dict[str, str] = {}
    digest = hashlib.sha256()
    reached_end = True
    logger = logging.getLogger("chess.pgn")
    previous_level = logger.level
    logger.setLevel(logging.CRITICAL)  # invalid games are counted, not logged one by one
    try:
        with partial.open("w", encoding="utf-8", newline="") as handle:
            for game_text in iter_game_texts(iter(text.readline, "")):
                game, reason = _parse(game_text)
                if game is None:
                    reasons[reason] = reasons.get(reason, 0) + 1
                    continue
                block = game_text if game_text.endswith("\n\n") else game_text.rstrip("\n") + "\n\n"
                handle.write(block)
                digest.update(block.encode("utf-8"))
                written += 1
                last = _headers(game)
                if written == 1:
                    first = last
                if written >= games:
                    reached_end = False
                    break
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    finally:
        logger.setLevel(previous_level)
    if written == 0:
        partial.unlink(missing_ok=True)
        raise SourceError("No valid games were found in the input.")
    # Prove the boundaries: the file must parse back into exactly `written` games.
    recount = sum(1 for _ in iter_source_games(describe_source(partial)))
    if recount != written:
        partial.unlink(missing_ok=True)
        raise SourceError(f"Sample check failed: wrote {written} games but read back {recount}.")
    partial.replace(output)
    report = SampleReport(
        games_written=written,
        games_skipped=sum(reasons.values()),
        skipped_reasons=reasons,
        games_requested=games,
        output_bytes=output.stat().st_size,
        output_sha256=digest.hexdigest(),
        compressed_input=compressed,
        reached_end_of_input=reached_end,
        first_game=first,
        last_game=last,
        source_url=source_url,
    )
    report_path = output.with_name(output.name + ".sample.json")
    report_path.write_text(json.dumps(asdict(report), indent=2) + "\n", encoding="utf-8")
    return report
