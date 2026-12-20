# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""A balanced, deterministic selection of puzzles from a stream of millions.

Balance: the target is split evenly across six difficulty bands (by Lichess
puzzle rating) and, within each band, across ten tactical motifs. A puzzle
tagged with several motifs can fill any of them, but counts once.

Determinism: every puzzle gets a priority from SHA-256 of the seed and its ID,
so the same file, settings and seed always give the same selection, in any
order of reading.

Bounded memory: for every band and motif only the best few candidates are
kept (a heap of ``reserve`` times the cell's target), however large the file.
Rules validation runs only for a candidate that would enter a heap, so the
python-chess cost does not grow with the file either.

De-duplication: a puzzle is skipped when its ID, the position the solver
sees, or its source game is already in the selection.
"""

from __future__ import annotations

import hashlib
import heapq
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from mythlab.puzzles.lichess import LichessPuzzle
from mythlab.puzzles.validate import CheckedPuzzle, check_puzzle


@dataclass(frozen=True, slots=True)
class Band:
    id: str
    label: str
    low: int
    high: int  # inclusive


@dataclass(frozen=True, slots=True)
class Motif:
    id: str
    label: str
    themes: frozenset[str]


BANDS: tuple[Band, ...] = (
    Band("b1", "Starter", 0, 999),
    Band("b2", "Developing", 1000, 1299),
    Band("b3", "Club", 1300, 1599),
    Band("b4", "Strong club", 1600, 1899),
    Band("b5", "Expert", 1900, 2199),
    Band("b6", "Master", 2200, 4000),
)

MOTIFS: tuple[Motif, ...] = (
    Motif("fork", "Forks", frozenset({"fork"})),
    Motif("pin", "Pins", frozenset({"pin"})),
    Motif("skewer", "Skewers", frozenset({"skewer"})),
    Motif("discovered", "Discovered attacks", frozenset({"discoveredAttack", "doubleCheck"})),
    Motif("sacrifice", "Sacrifices", frozenset({"sacrifice"})),
    Motif("mate", "Checkmates", frozenset({"mate"})),
    Motif("deflection", "Deflections", frozenset({"deflection"})),
    Motif("attraction", "Decoys", frozenset({"attraction"})),
    Motif("hanging", "Hanging pieces", frozenset({"hangingPiece"})),
    Motif("promotion", "Promotions", frozenset({"promotion", "advancedPawn"})),
)


@dataclass(frozen=True, slots=True)
class Filters:
    """Quality bars, applied before anything else. The defaults keep well-established puzzles."""

    max_rating_deviation: int = 90
    min_popularity: int = 80
    min_plays: int = 200
    max_solver_moves: int = 5

    def reason(self, puzzle: LichessPuzzle) -> str | None:
        if puzzle.rating_deviation > self.max_rating_deviation:
            return "rating_uncertain"
        if puzzle.popularity < self.min_popularity:
            return "unpopular"
        if puzzle.plays < self.min_plays:
            return "few_plays"
        if len(puzzle.moves) // 2 > self.max_solver_moves:
            return "too_long"
        return None


@dataclass(frozen=True, slots=True)
class Selected:
    checked: CheckedPuzzle
    band: str
    motif: str


STAGES = (
    "in_rating_range",
    "with_listed_motif",
    "passed_quality_filters",
    "shortlisted_for_rules_check",
    "passed_rules_check",
    "selected",
)


@dataclass
class SelectionStats:
    candidates: int = 0
    # How many puzzles reached each stage, in order; see ``STAGES``.
    stages: Counter[str] = field(default_factory=Counter)
    filtered: Counter[str] = field(default_factory=Counter)
    invalid: Counter[str] = field(default_factory=Counter)
    engine_rejected: Counter[str] = field(default_factory=Counter)
    duplicates: Counter[str] = field(default_factory=Counter)
    shortfall: dict[str, int] = field(default_factory=dict)


Verifier = Callable[[CheckedPuzzle], str | None]


def band_for(rating: int) -> Band | None:
    return next((b for b in BANDS if b.low <= rating <= b.high), None)


def motifs_for(themes: Iterable[str]) -> list[Motif]:
    present = set(themes)
    return [m for m in MOTIFS if m.themes & present]


def priority(seed: int, puzzle_id: str) -> int:
    return int.from_bytes(hashlib.sha256(f"{seed}:{puzzle_id}".encode()).digest()[:8], "big")


def split(total: int, parts: int) -> list[int]:
    """``total`` split into ``parts`` near-equal whole numbers, larger shares first."""
    base, extra = divmod(total, parts)
    return [base + (1 if i < extra else 0) for i in range(parts)]


class Reservoirs:
    """For every band and motif, the ``capacity`` candidates with the lowest priority."""

    def __init__(self, targets: dict[tuple[str, str], int], reserve: int) -> None:
        self.capacity = {key: max(1, n * reserve) for key, n in targets.items()}
        self.heaps: dict[tuple[str, str], list[tuple[int, str, CheckedPuzzle]]] = {
            key: [] for key in targets
        }

    def would_accept(self, key: tuple[str, str], rank: int) -> bool:
        heap = self.heaps[key]
        return len(heap) < self.capacity[key] or -heap[0][0] > rank

    def add(self, key: tuple[str, str], rank: int, checked: CheckedPuzzle) -> None:
        heap = self.heaps[key]
        entry = (-rank, checked.puzzle.id, checked)
        if len(heap) < self.capacity[key]:
            heapq.heappush(heap, entry)
        else:
            heapq.heapreplace(heap, entry)

    def ordered(self, key: tuple[str, str]) -> list[CheckedPuzzle]:
        return [c for _, _, c in sorted(self.heaps[key], key=lambda e: (-e[0], e[1]))]


def cell_targets(total: int) -> dict[tuple[str, str], int]:
    targets: dict[tuple[str, str], int] = {}
    for band, band_total in zip(BANDS, split(total, len(BANDS)), strict=True):
        for motif, n in zip(MOTIFS, split(band_total, len(MOTIFS)), strict=True):
            targets[(band.id, motif.id)] = n
    return targets


def select(  # noqa: PLR0912, PLR0915 - streaming pass, then a round-robin pick
    puzzles: Iterable[LichessPuzzle],
    *,
    total: int = 3000,
    seed: int = 0,
    filters: Filters | None = None,
    reserve: int = 4,
    verifier: Verifier | None = None,
    progress: Callable[[int], None] | None = None,
) -> tuple[list[Selected], SelectionStats]:
    filters = filters or Filters()
    stats = SelectionStats()
    targets = cell_targets(total)
    pools = Reservoirs(targets, reserve)

    for index, puzzle in enumerate(puzzles, start=1):
        if progress and index % 100_000 == 0:
            progress(index)
        stats.candidates += 1
        band = band_for(puzzle.rating)
        if band is None:
            stats.filtered["rating_out_of_range"] += 1
            continue
        stats.stages["in_rating_range"] += 1
        motifs = motifs_for(puzzle.themes)
        if not motifs:
            stats.filtered["no_listed_motif"] += 1
            continue
        stats.stages["with_listed_motif"] += 1
        reason = filters.reason(puzzle)
        if reason:
            stats.filtered[reason] += 1
            continue
        stats.stages["passed_quality_filters"] += 1
        rank = priority(seed, puzzle.id)
        keys = [(band.id, m.id) for m in motifs if pools.would_accept((band.id, m.id), rank)]
        if not keys:
            continue
        stats.stages["shortlisted_for_rules_check"] += 1
        checked = check_puzzle(puzzle)
        if isinstance(checked, str):
            stats.invalid[checked] += 1
            continue
        stats.stages["passed_rules_check"] += 1
        for key in keys:
            pools.add(key, rank, checked)

    chosen: list[Selected] = []
    seen_ids: set[str] = set()
    seen_positions: set[str] = set()
    seen_games: set[str] = set()

    def usable(checked: CheckedPuzzle) -> bool:
        p = checked.puzzle
        for label, seen, value in (
            ("id", seen_ids, p.id),
            ("position", seen_positions, checked.start_key),
            ("game", seen_games, p.game_id),
        ):
            if value in seen:
                stats.duplicates[label] += 1
                return False
        if verifier is not None:
            problem = verifier(checked)
            if problem:
                stats.engine_rejected[problem] += 1
                seen_ids.add(p.id)  # never ask the engine twice about one puzzle
                return False
        return True

    for band in BANDS:
        queues = {m.id: pools.ordered((band.id, m.id)) for m in MOTIFS}
        quota = {m.id: targets[(band.id, m.id)] for m in MOTIFS}
        band_target = sum(quota.values())
        filled = Counter[str]()

        # Each motif in turn takes its next usable candidate until it has its
        # share. When motifs run dry, their unmet share moves to the motifs
        # that still have candidates, so the band reaches its target if it can.
        while sum(filled.values()) < band_target:
            drawing = [m.id for m in MOTIFS if filled[m.id] < quota[m.id] and queues[m.id]]
            if not drawing:
                dry = [m.id for m in MOTIFS if filled[m.id] < quota[m.id]]
                open_motifs = [m.id for m in MOTIFS if queues[m.id]]
                if not dry or not open_motifs:
                    break
                deficit = sum(quota[m] - filled[m] for m in dry)
                for m in dry:
                    quota[m] = filled[m]
                for m, extra in zip(open_motifs, split(deficit, len(open_motifs)), strict=True):
                    quota[m] += extra
                continue
            for motif_id in drawing:
                if sum(filled.values()) >= band_target:
                    break
                queue = queues[motif_id]
                while queue:
                    candidate = queue.pop(0)
                    if usable(candidate):
                        p = candidate.puzzle
                        seen_ids.add(p.id)
                        seen_positions.add(candidate.start_key)
                        seen_games.add(p.game_id)
                        chosen.append(Selected(candidate, band.id, motif_id))
                        filled[motif_id] += 1
                        break
        stats.stages["selected"] += sum(filled.values())
        for motif in MOTIFS:
            short = targets[(band.id, motif.id)] - filled[motif.id]
            if short > 0:
                stats.shortfall[f"{band.id}/{motif.id}"] = short
    return chosen, stats
