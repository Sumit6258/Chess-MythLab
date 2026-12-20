# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Lichess-format puzzle files for tests, generated with python-chess.

The rows are constructed, not taken from Lichess: legal lines from seeded
random games tagged with motifs, real back-rank mates for the mate themes, and
deliberately broken or duplicated rows. IDs start with "T" so they can never be
mistaken for real Lichess puzzle IDs.
"""

from __future__ import annotations

import csv
import io
import random
from pathlib import Path

import chess
import zstandard

HEADER = [
    "PuzzleId",
    "FEN",
    "Moves",
    "Rating",
    "RatingDeviation",
    "Popularity",
    "NbPlays",
    "Themes",
    "GameUrl",
    "OpeningTags",
    "DailyDate",
]
MOTIF_THEMES = [
    "fork",
    "pin",
    "skewer",
    "discoveredAttack",
    "sacrifice",
    "deflection",
    "attraction",
    "hangingPiece",
    "promotion",
]
BAND_RATINGS = [800, 1150, 1450, 1750, 2050, 2400]
ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def puzzle_id(n: int) -> str:
    out = ""
    for _ in range(4):
        n, r = divmod(n, len(ALPHABET))
        out = ALPHABET[r] + out
    return "T" + out


def game_url(n: int, ply: int = 20) -> str:
    """The form the real database uses: https://lichess.org/game/<id>#<ply>."""
    return f"https://lichess.org/game/G{n:07d}#{ply}"


def back_rank_mates() -> list[tuple[str, list[str]]]:
    """(FEN before the opponent's move, [opponent move, mating move]), both colours."""
    found: list[tuple[str, list[str]]] = []
    for rook_file in "abcd":
        for pawn_file in "abcde":
            if pawn_file == rook_file:
                continue
            for push in (1, 2):
                # White mates: black king g8 behind f7 g7 h7; black makes a pawn move first.
                board = chess.Board(None)
                for sq in ("f7", "g7", "h7", f"{pawn_file}7"):
                    board.set_piece_at(chess.parse_square(sq), chess.Piece(chess.PAWN, chess.BLACK))
                board.set_piece_at(chess.G8, chess.Piece(chess.KING, chess.BLACK))
                board.set_piece_at(chess.G1, chess.Piece(chess.KING, chess.WHITE))
                for sq in ("f2", "g2", "h2"):
                    board.set_piece_at(chess.parse_square(sq), chess.Piece(chess.PAWN, chess.WHITE))
                board.set_piece_at(
                    chess.parse_square(f"{rook_file}1"), chess.Piece(chess.ROOK, chess.WHITE)
                )
                board.turn = chess.BLACK
                first = f"{pawn_file}7{pawn_file}{7 - push}"
                mate = f"{rook_file}1{rook_file}8"
                found.append((board.fen(), [first, mate]))
                mirrored = board.mirror()
                found.append(
                    (
                        mirrored.fen(),
                        [f"{pawn_file}2{pawn_file}{2 + push}", f"{rook_file}8{rook_file}1"],
                    )
                )
    return found


def random_line(rng: random.Random, solver_moves: int) -> tuple[str, list[str]] | None:
    board = chess.Board()
    for _ in range(rng.randint(8, 40)):
        moves = list(board.legal_moves)
        if not moves or board.is_game_over():
            return None
        board.push(rng.choice(moves))
    fen = board.fen()
    line: list[str] = []
    for _ in range(solver_moves * 2):
        moves = list(board.legal_moves)
        if not moves:
            return None
        move = rng.choice(moves)
        line.append(move.uci())
        board.push(move)
        if board.is_game_over() and len(line) < solver_moves * 2:
            return None
    if board.is_checkmate():
        return None
    return fen, line


def rows(seed: int = 1, per_cell: int = 12) -> list[dict[str, str]]:
    """Valid rows for every band and motif, plus mates, duplicates and broken rows."""
    rng = random.Random(seed)
    out: list[dict[str, str]] = []
    n = 0

    def add(fen: str, moves: list[str], rating: int, themes: str, game: int, **extra: str) -> None:
        nonlocal n
        n += 1
        row = {
            "PuzzleId": puzzle_id(n),
            "FEN": fen,
            "Moves": " ".join(moves),
            "Rating": str(rating),
            "RatingDeviation": "75",
            "Popularity": "92",
            "NbPlays": "1500",
            "Themes": themes,
            "GameUrl": game_url(game),
            "OpeningTags": "",
            "DailyDate": "",
        }
        row.update(extra)
        out.append(row)

    game = 0
    for rating in BAND_RATINGS:
        for theme in MOTIF_THEMES:
            made = 0
            while made < per_cell:
                line = random_line(rng, rng.choice([1, 2]))
                if line is None:
                    continue
                game += 1
                add(
                    line[0],
                    line[1],
                    rating + rng.randint(-40, 40),
                    f"{theme} middlegame short",
                    game,
                )
                made += 1
    mates = back_rank_mates()
    for index, (fen, moves) in enumerate(mates):
        game += 1
        rating = BAND_RATINGS[index % len(BAND_RATINGS)]
        add(fen, moves, rating, "mate mateIn1 backRankMate oneMove", game)
    # Duplicates: same position as the first mate (new ID, new game), and same game as the second.
    game += 1
    add(mates[0][0], mates[0][1], BAND_RATINGS[0], "mate mateIn1 backRankMate", game)
    add(mates[1][0], mates[1][1], BAND_RATINGS[1], "mate mateIn1", game - 1)
    # Broken rows: each must be rejected by the reader, the filters or the rules check.
    fen, moves = mates[2]
    add(fen, [moves[0], "e1e8"], 1200, "fork short", 900001)  # illegal: no piece on e1
    add(fen, moves[:1], 1200, "fork short", 900002, Moves=moves[0])  # odd line length
    add(fen, [moves[0], "h2h3"], 1200, "mate mateIn1", 900003)  # mate theme, no mate
    add("not a fen at all x y", moves, 1200, "fork", 900004)
    add(fen, moves, 1200, "fork", 900005, Popularity="10")  # filtered: unpopular
    add(fen, moves, 1200, "fork", 900006, RatingDeviation="300")  # filtered: rating uncertain
    add(fen, moves, 1200, "crushing", 900007)  # no listed motif
    add(fen, moves, 1200, "fork", 900008, PuzzleId="bad id!")
    return out


def write(path: Path, data: list[dict[str, str]]) -> Path:
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=HEADER, lineterminator="\n")
    writer.writeheader()
    writer.writerows(data)
    raw = text.getvalue().encode()
    if path.name.endswith(".zst"):
        raw = zstandard.ZstdCompressor().compress(raw)
    path.write_bytes(raw)
    return path
