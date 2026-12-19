# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""PGN import and export.

Two entry points with different memory profiles:

* ``iter_games`` streams games one at a time from any text handle. Memory use
  is flat whatever the file size; Phase 2 builds the Position Foundry on it.
* ``parse_pgn_text`` parses one game from a string for the interactive
  explorer, with a size limit.

Exports are plain standard PGN. Ownership metadata is never written into PGN
headers or comments, so files stay compatible with every chess program.
"""

from __future__ import annotations

import io
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import TextIO

import chess
import chess.pgn

from mythlab.chess.board_state import MoveError, PlayedMove, replay
from mythlab.chess.positions import STARTING_FEN, parse_fen

MAX_PGN_CHARS = 1_000_000


class PgnError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ParsedGame:
    headers: dict[str, str]
    start_fen: str
    moves: list[PlayedMove]
    result: str
    errors: list[str] = field(default_factory=list)
    has_variations: bool = False


def iter_games(handle: TextIO) -> Iterator[chess.pgn.Game]:
    """Yield games one by one. Never holds more than one game in memory."""
    while True:
        game = chess.pgn.read_game(handle)
        if game is None:
            return
        yield game


def iter_pgn_file(path: Path) -> Iterator[chess.pgn.Game]:
    # errors="replace": real-world PGN files contain stray bytes in player
    # names; one bad byte must not abort a multi-gigabyte import.
    with path.open(encoding="utf-8", errors="replace") as handle:
        yield from iter_games(handle)


def _has_variations(game: chess.pgn.Game) -> bool:
    node: chess.pgn.GameNode = game
    while node.variations:
        if len(node.variations) > 1:
            return True
        node = node.variations[0]
    return False


def parse_pgn_text(text: str) -> ParsedGame:
    """Parse the first game in ``text`` (main line only)."""
    if len(text) > MAX_PGN_CHARS:
        raise PgnError(f"PGN text is larger than {MAX_PGN_CHARS:,} characters.")
    game = chess.pgn.read_game(io.StringIO(text))
    if game is None:
        raise PgnError("No game found in the PGN text.")

    try:
        board = game.board()  # honours [SetUp "1"] [FEN "..."] headers
    except ValueError as exc:
        # A malformed FEN tag or an unknown variant. Report it as the same
        # client error as any other bad input instead of a server error.
        if "FEN" in game.headers:
            parse_fen(game.headers["FEN"])  # raises FenError with the problems listed
        raise PgnError(str(exc)) from exc
    start_fen = board.fen()
    played: list[PlayedMove] = []
    for ply, move in enumerate(game.mainline_moves(), start=1):
        san = board.san(move)
        board.push(move)
        played.append(PlayedMove(ply=ply, uci=move.uci(), san=san, fen_after=board.fen()))

    errors = [str(err) for err in game.errors]
    if (
        not played
        and not errors
        and not game.headers.get("FEN")
        and not text.strip().startswith("[")
    ):
        # read_game is lenient: random text parses as an empty game.
        raise PgnError("The text does not contain any PGN moves or headers.")
    return ParsedGame(
        headers=dict(game.headers),
        start_fen=start_fen,
        moves=played,
        result=game.headers.get("Result", "*"),
        errors=errors,
        has_variations=_has_variations(game),
    )


def export_pgn(start_fen: str, moves: list[str], headers: dict[str, str] | None = None) -> str:
    """Write a standard PGN for a start position and UCI move list.

    Moves are fully validated by ``replay`` first, so an exported PGN is always
    legal. The result header is set from the final position when the game is
    over, otherwise ``*``.
    """
    result = replay(start_fen, moves)
    board = chess.Board(result.start_fen)
    game = chess.pgn.Game()
    game.headers["Event"] = "Chess MythLab exploration"
    game.headers["Site"] = "?"
    game.headers["Date"] = date.today().strftime("%Y.%m.%d")
    if result.start_fen != STARTING_FEN:
        game.setup(board)
    node: chess.pgn.GameNode = game
    for played in result.moves:
        node = node.add_variation(chess.Move.from_uci(played.uci))
    assert result.state is not None
    game.headers["Result"] = result.state.outcome.result if result.state.outcome else "*"
    for key, value in (headers or {}).items():
        if key in {"FEN", "SetUp", "Result"}:
            continue  # derived from the moves, never taken from the client
        game.headers[key] = value
    exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=False)
    return game.accept(exporter) + "\n"


__all__ = [
    "MAX_PGN_CHARS",
    "MoveError",
    "ParsedGame",
    "PgnError",
    "export_pgn",
    "iter_games",
    "iter_pgn_file",
    "parse_pgn_text",
]
