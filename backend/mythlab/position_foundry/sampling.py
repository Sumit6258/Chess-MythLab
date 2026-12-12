# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Deterministic sampling of positions from games.

Positions from one game are strongly correlated, so a game contributes only a
few, spread apart. Which plies are chosen depends only on the dataset seed and
the game's identity. Re-running with the same seed, or resuming an interrupted
run, selects exactly the same positions.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SamplingPolicy:
    skip_opening_plies: int = 10
    max_per_game: int = 4
    min_gap_plies: int = 4
    seed: int = 0

    def __post_init__(self) -> None:
        if self.skip_opening_plies < 0 or self.max_per_game < 1 or self.min_gap_plies < 1:
            raise ValueError("Invalid sampling policy.")


def game_rng(seed: int, game_id: str) -> random.Random:
    """A random generator unique to (seed, game).

    Seeded from SHA-256 rather than ``hash()``, which differs between Python
    processes and would break reproducibility. This is reproducible sampling,
    not security, so a seeded PRNG is exactly what is wanted.
    """
    digest = hashlib.sha256(f"{seed}:{game_id}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))  # noqa: S311


def choose_plies(total_plies: int, game_id: str, policy: SamplingPolicy) -> list[int]:
    """Pick ply numbers (1 = position after the first move) for one game.

    Candidates start after the opening region. They are visited in a random
    order and accepted only if at least ``min_gap_plies`` away from earlier
    picks, so a game's positions are spread out rather than consecutive.
    """
    first = policy.skip_opening_plies + 1
    if total_plies < first:
        return []
    candidates = list(range(first, total_plies + 1))
    game_rng(policy.seed, game_id).shuffle(candidates)
    chosen: list[int] = []
    for ply in candidates:
        if all(abs(ply - c) >= policy.min_gap_plies for c in chosen):
            chosen.append(ply)
            if len(chosen) == policy.max_per_game:
                break
    return sorted(chosen)
