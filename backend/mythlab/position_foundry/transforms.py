# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Transforms that derive new positions from existing ones.

A transform turns a parent position into a child position. Children are
labelled ``origin = "constructed"`` with the parent's ID and the transform
name, and they inherit the parent's leakage group, so a position and its
derivative can never end up on opposite sides of a train/test split.

Why colour swap is "constructed": mirroring a reachable position does not
always give a reachable one. The mirrored starting position, for example, has
Black to move with every piece at home, which no legal game can produce
(knights would need an odd number of moves to return to their squares).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Final

import chess

from mythlab.chess.positions import colour_swap
from mythlab.position_foundry.records import build_record

TransformFn = Callable[[chess.Board], chess.Board | None]

TRANSFORMS: Final[dict[str, TransformFn]] = {
    "colour_swap": colour_swap,
}


def derive_record(
    parent: dict[str, Any], transform: str, *, seed: int, source: str
) -> dict[str, Any] | None:
    """Apply ``transform`` to a stored parent row; None if the result is not a valid position."""
    fn = TRANSFORMS.get(transform)
    if fn is None:
        raise ValueError(f"Unknown transform {transform!r}; available: {sorted(TRANSFORMS)}")
    child = fn(chess.Board(parent["fen"]))
    if child is None or not child.is_valid():
        return None
    return build_record(
        child,
        origin="constructed",
        source=source,
        generation_method=f"transform_{transform}_v1",
        seed=seed,
        group_id=parent["group_id"],
        source_game_id=parent.get("source_game_id"),
        source_ply=parent.get("source_ply"),
        parent_position_id=parent["position_id"],
        transform=transform,
    )
