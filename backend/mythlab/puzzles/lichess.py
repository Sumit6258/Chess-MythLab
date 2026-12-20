# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Streaming reader for the Lichess puzzle database (``lichess_db_puzzle.csv.zst``).

The file is a CSV with the header::

    PuzzleId,FEN,Moves,Rating,RatingDeviation,Popularity,NbPlays,Themes,GameUrl,OpeningTags,DailyDate

``FEN`` is the position before the opponent's move; ``Moves`` are UCI moves,
the first by the opponent and the rest the solution. The reader decompresses
on the fly (the file is never unpacked to disk), parses one row at a time, and
reports rows it cannot use instead of stopping. Memory use does not depend on
the size of the file.
"""

from __future__ import annotations

import csv
import io
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

REQUIRED_COLUMNS = (
    "PuzzleId",
    "FEN",
    "Moves",
    "Rating",
    "RatingDeviation",
    "Popularity",
    "NbPlays",
    "Themes",
    "GameUrl",
)
PUZZLE_ID = re.compile(r"^[A-Za-z0-9]{5,8}$")
UCI_MOVE = re.compile(r"^[a-h][1-8][a-h][1-8][qrbn]?$")
THEME = re.compile(r"^[A-Za-z0-9]{1,40}$")
# The database writes https://lichess.org/game/<id>[/white|/black][#ply]; the shorter
# https://lichess.org/<id>... form is accepted too. The game ID is captured, not sliced.
GAME_URL = re.compile(
    r"^https://lichess\.org/(?:game/)?(?P<game>[A-Za-z0-9]{8,12})(?:/(?:white|black))?(?:#\d{1,4})?$"
)
MAX_FIELD = 400
# CSV fields are short; this bounds memory if a malformed file has a huge field.
csv.field_size_limit(64 * 1024)


class PuzzleFileError(ValueError):
    """The file is not a Lichess puzzle CSV."""


@dataclass(frozen=True, slots=True)
class LichessPuzzle:
    id: str
    fen: str
    moves: tuple[str, ...]
    rating: int
    rating_deviation: int
    popularity: int
    plays: int
    themes: tuple[str, ...]
    game_url: str
    opening_tags: tuple[str, ...] = ()

    @property
    def game_id(self) -> str:
        """The source game's ID, so two puzzles from one game can be told apart."""
        found = GAME_URL.match(self.game_url)
        return found.group("game") if found else self.game_url


@dataclass
class ReadStats:
    rows: int = 0
    rejected: Counter[str] = field(default_factory=Counter)


def _int(value: str, low: int, high: int) -> int | None:
    try:
        number = int(value)
    except ValueError:
        return None
    return number if low <= number <= high else None


def parse_row(row: dict[str, str]) -> LichessPuzzle | str:  # noqa: PLR0911 - one reason per check
    """A puzzle, or the reason the row was rejected."""
    if any(len(row.get(name) or "") > MAX_FIELD for name in REQUIRED_COLUMNS):
        return "field_too_long"
    puzzle_id = (row.get("PuzzleId") or "").strip()
    if not PUZZLE_ID.match(puzzle_id):
        return "bad_id"
    moves = tuple((row.get("Moves") or "").split())
    if len(moves) < 2 or not all(UCI_MOVE.match(m) for m in moves):
        return "bad_moves"
    rating = _int(row.get("Rating") or "", 100, 4000)
    deviation = _int(row.get("RatingDeviation") or "", 0, 1000)
    popularity = _int(row.get("Popularity") or "", -100, 100)
    plays = _int(row.get("NbPlays") or "", 0, 1_000_000_000)
    if rating is None or deviation is None or popularity is None or plays is None:
        return "bad_numbers"
    themes = tuple((row.get("Themes") or "").split())
    if not themes or not all(THEME.match(t) for t in themes):
        return "bad_themes"
    game_url = (row.get("GameUrl") or "").strip()
    if not GAME_URL.match(game_url):
        return "bad_game_url"
    fen = " ".join((row.get("FEN") or "").split())
    if not fen or len(fen.split(" ")) != 6:
        return "bad_fen"
    tags = tuple(
        t for t in (row.get("OpeningTags") or "").split() if THEME.match(t.replace("_", ""))
    )
    return LichessPuzzle(
        puzzle_id, fen, moves, rating, deviation, popularity, plays, themes, game_url, tags
    )


def _open_text(path: Path) -> io.TextIOBase:
    raw = path.open("rb")
    if path.name.endswith(".zst"):
        import zstandard  # noqa: PLC0415 - only needed for compressed files

        stream = zstandard.ZstdDecompressor().stream_reader(raw, closefd=True)
        return io.TextIOWrapper(stream, encoding="utf-8", newline="")
    return io.TextIOWrapper(raw, encoding="utf-8", newline="")


def read_puzzles(path: Path, stats: ReadStats | None = None) -> Iterator[LichessPuzzle]:
    """Yield the usable puzzles of a ``.csv`` or ``.csv.zst`` file, one at a time."""
    stats = stats if stats is not None else ReadStats()
    with _open_text(path) as text:
        reader = csv.DictReader(text)
        header = reader.fieldnames or []
        missing = [name for name in REQUIRED_COLUMNS if name not in header]
        if missing:
            raise PuzzleFileError(
                f"{path.name} is not a Lichess puzzle file: missing column(s) {', '.join(missing)}."
            )
        for row in reader:
            stats.rows += 1
            parsed = parse_row(row)
            if isinstance(parsed, str):
                stats.rejected[parsed] += 1
                continue
            yield parsed
