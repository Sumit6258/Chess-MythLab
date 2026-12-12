# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Fixed reference positions for the benchmark and the determinism check.

Openings are given as move sequences from the start, so every position is
legal by construction; the endgames are given as FEN. Together they cover an
opening, quiet and sharp middlegames, closed and open structures, a tactical
test position and three kinds of endgame. The set is versioned: changing it
changes benchmark numbers, so a change is a new version.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache

import chess

REFERENCE_SET_VERSION = 1


@dataclass(frozen=True)
class ReferencePosition:
    name: str
    fen: str


_OPENINGS: tuple[tuple[str, str], ...] = (
    ("Start position", ""),
    ("Queen's Gambit Declined", "d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O Nf3 h6 Bh4 b6"),
    ("Sicilian Najdorf", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3 e5 Nb3 Be6 f3 Be7"),
    ("French Advance (closed centre)", "e4 e6 d4 d5 e5 c5 c3 Nc6 Nf3 Qb6 a3 c4"),
    ("Closed Ruy Lopez", "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3"),
)
_FENS: tuple[tuple[str, str], ...] = (
    (
        "Kiwipete (tactical test position)",
        "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    ),
    ("Lucena rook endgame", "1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1"),
    ("Pawn endgame", "8/pp3k2/2p1p1p1/3pP1Pp/3P3P/2P5/PP3K2/8 w - - 0 30"),
)


@cache
def reference_positions() -> tuple[ReferencePosition, ...]:
    out = []
    for name, moves in _OPENINGS:
        board = chess.Board()
        for san in moves.split():
            board.push_san(san)
        out.append(ReferencePosition(name, board.fen()))
    for name, fen in _FENS:
        board = chess.Board(fen)
        if not board.is_valid():
            raise ValueError(f"Invalid reference position: {name}")
        out.append(ReferencePosition(name, board.fen()))
    return tuple(out)
