# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Population filters and the deterministic drawing of experiment units.

Every filter a spec may use is listed in ``FILTERS`` with its definition.
Unknown keys are an error. Filters are applied in two stages:

1. **Dataset filters**, computed from stored Foundry columns (phase,
   openness, quiet flag, material signature, bishop-pair flags, bitboards).
   Live counts use exactly these.
2. **Evaluation filters** (``abs_eval_cp_max``) need an engine evaluation of
   the original position. They are stored in the spec and applied when Phase 5
   evaluates; counts are labelled "before evaluation-based filters".

Drawing units: eligible rows are ordered by SHA-256 of ``"<seed>:<position_id>"``
(the same order on every machine), at most ``max_units_per_group`` per game
are taken, each candidate's arm variants are built and checked, and the first
``n_units`` candidates whose variants all pass become the units. The same spec
and the same datasets therefore always give the same units, which is what
``mythlab experiment verify`` proves.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import chess
import polars as pl

from mythlab.compiler.spec import ExperimentSpec
from mythlab.compiler.transforms import RIM, bishop_pair_owner, build_variant
from mythlab.position_foundry.reader import scan


class FilterError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class FilterDef:
    definition: str
    stage: str  # "dataset" | "evaluation"
    validate: Callable[[Any], Any]


def _range(low: float, high: float) -> Callable[[Any], Any]:
    def check(value: Any) -> dict[str, float]:
        if not isinstance(value, dict) or not value or set(value) - {"min", "max"}:
            raise FilterError("expects {min: number, max: number} (either or both)")
        out: dict[str, float] = {}
        for key, number in value.items():
            if isinstance(number, bool) or not isinstance(number, (int, float)):
                raise FilterError(f"{key} must be a number")
            if not low <= number <= high:
                raise FilterError(f"{key} must be between {low} and {high}")
            out[key] = float(number)
        if "min" in out and "max" in out and out["min"] > out["max"]:
            raise FilterError("min is greater than max")
        return out

    return check


def _flag(value: Any) -> bool:
    if value is not True:
        raise FilterError("expects true (omit the filter to turn it off)")
    return True


def _choice(*options: str) -> Callable[[Any], Any]:
    def check(value: Any) -> str:
        if value not in options:
            raise FilterError(f"expects one of {', '.join(options)}")
        return str(value)

    return check


def _minor_pieces(value: Any) -> dict[str, dict[str, int]]:
    if (
        not isinstance(value, dict)
        or set(value) != {"exactly"}
        or not isinstance(value["exactly"], dict)
    ):
        raise FilterError("expects {exactly: {B: count, N: count}}")
    counts = value["exactly"]
    if set(counts) - {"B", "N"} or not counts:
        raise FilterError("counts are given for B and N only")
    for key, number in counts.items():
        if isinstance(number, bool) or not isinstance(number, int) or not 0 <= number <= 10:
            raise FilterError(f"{key} must be a whole number from 0 to 10")
    return {"exactly": {k: int(v) for k, v in counts.items()}}


def _fraction(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise FilterError("expects a number from 0 to 1")
    return float(value)


def _centipawns(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 3000:
        raise FilterError("expects a whole number of centipawns from 0 to 3000")
    return int(value)


FILTERS: dict[str, FilterDef] = {
    "phase": FilterDef(
        "Non-pawn material of both sides divided by that at the start (1 opening, 0 pawn endgame); methodology 4.",
        "dataset",
        _range(0.0, 1.0),
    ),
    "openness_index": FilterDef(
        "Openness index O from pawn count, open and half-open files and locked pawns; open means O >= 0.60.",
        "dataset",
        _range(0.0, 1.0),
    ),
    "is_quiet": FilterDef(
        "Quiet test version 2: not in check, no winning capture by static exchange, no promotion available.",
        "dataset",
        _flag,
    ),
    "exclude_in_check": FilterDef("The side to move is not in check.", "dataset", _flag),
    "quality_min": FilterDef(
        "Foundry quality score of at least this value (0 to 1).", "dataset", _fraction
    ),
    "queens_on_board": FilterDef(
        "any, present (at least one queen) or absent (no queens).",
        "dataset",
        _choice("any", "present", "absent"),
    ),
    "owner_has_bishop_pair": FilterDef(
        "Exactly one side has bishops on both square colours; that side is the owner of the pieces under study.",
        "dataset",
        _flag,
    ),
    "opponent_minor_pieces": FilterDef(
        "The owner's opponent has exactly these numbers of bishops (B) and knights (N).",
        "dataset",
        _minor_pieces,
    ),
    "owner_knight_on_rim": FilterDef(
        "The side to move (the owner) has a knight on the a- or h-file or on the first or eighth rank.",
        "dataset",
        _flag,
    ),
    "abs_eval_cp_max": FilterDef(
        "Engine evaluation of the original position within plus or minus this many centipawns. "
        "Applied in Phase 5, when positions are evaluated.",
        "evaluation",
        _centipawns,
    ),
}

# Which side's pieces a template studies.
OWNER_RULES = {
    "minor_piece_pair_substitution": "bishop_pair_side",
    "knight_rim_relocation": "side_to_move",
}

COLUMNS = [
    "position_id",
    "fen",
    "side_to_move",
    "origin",
    "group_id",
    "phase",
    "openness_index",
    "is_quiet",
    "in_check",
    "quality_score",
    "material_signature",
    "bishop_pair_w",
    "bishop_pair_b",
    "bitboards",
]


def validate_filters(filters: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in filters.items():
        definition = FILTERS.get(key)
        if definition is None:
            known = ", ".join(sorted(FILTERS))
            raise ValueError(f"unknown filter '{key}'. Known filters: {known}")
        try:
            out[key] = definition.validate(value)
        except FilterError as exc:
            raise ValueError(f"filter '{key}' {exc}") from None
    if out.get("queens_on_board") == "any":
        del out["queens_on_board"]
    return out


# ------------------------------------------------------------------ dataset filters


def _expression(filters: dict[str, Any], origins: list[str]) -> pl.Expr:
    col = pl.col
    expr = col("origin").is_in(origins)
    if rng := filters.get("phase"):
        if "min" in rng:
            expr &= col("phase") >= rng["min"]
        if "max" in rng:
            expr &= col("phase") <= rng["max"]
    if rng := filters.get("openness_index"):
        if "min" in rng:
            expr &= col("openness_index") >= rng["min"]
        if "max" in rng:
            expr &= col("openness_index") <= rng["max"]
    if filters.get("is_quiet"):
        expr &= col("is_quiet")
    if filters.get("exclude_in_check"):
        expr &= ~col("in_check")
    if (quality := filters.get("quality_min")) is not None:
        expr &= col("quality_score") >= quality
    queens = filters.get("queens_on_board")
    if queens == "present":
        expr &= col("material_signature").str.contains("Q")
    elif queens == "absent":
        expr &= ~col("material_signature").str.contains("Q")
    if filters.get("owner_has_bishop_pair"):
        expr &= col("bishop_pair_w") ^ col("bishop_pair_b")
    return expr


def _side_counts(signature: str) -> tuple[Counter[str], Counter[str]]:
    white, _, black = signature.partition("-")
    return Counter(white), Counter(black)


def _row_owner(row: dict[str, Any], rule: str) -> chess.Color | None:
    if rule == "bishop_pair_side":
        if row["bishop_pair_w"] and not row["bishop_pair_b"]:
            return chess.WHITE
        if row["bishop_pair_b"] and not row["bishop_pair_w"]:
            return chess.BLACK
        return None
    return chess.WHITE if row["side_to_move"] == "w" else chess.BLACK


def _knights_bitboard(bitboards: bytes, colour: chess.Color) -> int:
    index = 1 if colour == chess.WHITE else 7  # White P N B R Q K, then Black
    return int.from_bytes(bitboards[index * 8 : index * 8 + 8], "little")


def _row_passes(row: dict[str, Any], filters: dict[str, Any], owner: chess.Color) -> bool:
    if minors := filters.get("opponent_minor_pieces"):
        white, black = _side_counts(row["material_signature"])
        opponent = black if owner == chess.WHITE else white
        for piece, count in minors["exactly"].items():
            if opponent[piece] != count:
                return False
    return not (
        filters.get("owner_knight_on_rim") and not _knights_bitboard(row["bitboards"], owner) & RIM
    )


@dataclass
class Candidate:
    dataset_id: str
    row: dict[str, Any]
    owner: chess.Color


def eligible(
    dataset_dirs: dict[str, Path], spec: ExperimentSpec
) -> tuple[list[Candidate], dict[str, int]]:
    """Rows that pass every dataset filter, de-duplicated by position ID, in spec order."""
    rule = OWNER_RULES.get(spec.template)
    if rule is None:
        raise FilterError(f"Template {spec.template} has no owner rule.")
    filters = spec.population.filters
    expr = _expression(filters, list(spec.population.origin))
    seen: set[str] = set()
    candidates: list[Candidate] = []
    scanned = column_pass = 0
    for dataset_id in spec.population.datasets:
        lazy = scan(dataset_dirs[dataset_id])
        if lazy is None:
            continue
        scanned += int(lazy.select(pl.len()).collect().item())
        frame = lazy.filter(expr).select(COLUMNS).collect()
        column_pass += len(frame)
        for row in frame.iter_rows(named=True):
            if row["position_id"] in seen:
                continue
            owner = _row_owner(row, rule)
            if owner is None or not _row_passes(row, filters, owner):
                continue
            seen.add(row["position_id"])
            candidates.append(Candidate(dataset_id, row, owner))
    counts = {
        "rows_scanned": scanned,
        "after_stored_column_filters": column_pass,
        "eligible": len(candidates),
    }
    return candidates, counts


def count(dataset_dirs: dict[str, Path], spec: ExperimentSpec) -> dict[str, Any]:
    candidates, counts = eligible(dataset_dirs, spec)
    groups = {c.row["group_id"] for c in candidates}
    capacity = sum(
        min(n, spec.sample.max_units_per_group)
        for n in Counter(c.row["group_id"] for c in candidates).values()
    )
    deferred = sorted(k for k in spec.population.filters if FILTERS[k].stage == "evaluation")
    return {
        **counts,
        "groups": len(groups),
        "max_units_given_group_limit": capacity,
        "n_units_requested": spec.sample.n_units,
        "deferred_filters": deferred,
        "note": "Counts are before evaluation-based filters and before constructed-position checks.",
    }


# ------------------------------------------------------------------ drawing units


@dataclass
class Unit:
    pair_id: str
    position_id: str
    dataset_id: str
    group_id: str
    origin: str
    owner: str
    arms: dict[str, dict[str, Any]]  # arm id -> {"fen", "position_id", "changed"}
    features: dict[str, Any]


@dataclass
class Draw:
    units: list[Unit]
    counts: dict[str, Any]
    rejected: dict[str, int] = field(default_factory=dict)
    exhausted: bool = False
    examined: int = 0


def _order_key(seed: int, position_id: str) -> str:
    return hashlib.sha256(f"{seed}:{position_id}".encode()).hexdigest()


def constructed_id(board: chess.Board) -> str:
    from mythlab.chess.positions import position_id  # noqa: PLC0415

    return position_id(board)


def draw(
    dataset_dirs: dict[str, Path],
    spec: ExperimentSpec,
    *,
    limit: int | None = None,
    max_candidates: int | None = None,
    on_step: Callable[[int, int], None] | None = None,
) -> Draw:
    """Units in their canonical order.

    ``limit`` stops after that many units (previews) and ``max_candidates``
    after examining that many candidates, so a preview of a population where
    almost every candidate fails a check still ends quickly. ``on_step`` is
    called with (units so far, units wanted) once per candidate; a job uses it
    to report progress and to stop at a candidate boundary when cancelled.
    """
    candidates, counts = eligible(dataset_dirs, spec)
    seed = spec.sample.seed
    candidates.sort(key=lambda c: _order_key(seed, c.row["position_id"]))
    wanted = min(limit or spec.sample.n_units, spec.sample.n_units)
    per_group: Counter[str] = Counter()
    rejected: Counter[str] = Counter()
    units: list[Unit] = []
    checks = list(spec.population.constructed_position_checks)
    original = spec.original_arm
    examined = 0
    stopped_early = False
    for candidate in candidates:
        if len(units) >= wanted:
            break
        if max_candidates is not None and examined >= max_candidates:
            stopped_early = True
            break
        examined += 1
        if on_step is not None:
            on_step(len(units), wanted)
        row = candidate.row
        group = row["group_id"]
        if per_group[group] >= spec.sample.max_units_per_group:
            rejected["group_limit"] += 1
            continue
        board = chess.Board(row["fen"])
        if (
            spec.template == "minor_piece_pair_substitution"
            and bishop_pair_owner(board) != candidate.owner
        ):
            rejected["not_applicable"] += 1
            continue
        arms: dict[str, dict[str, Any]] = {
            original: {"fen": row["fen"], "position_id": row["position_id"], "changed": {}}
        }
        failed: str | None = None
        for arm in spec.arms:
            if arm.transform is None:
                continue
            variant = build_variant(
                board,
                arm.transform,
                candidate.owner,
                seed=seed,
                position_id=row["position_id"],
                arm_id=arm.id,
                checks=checks,
            )
            if variant.board is None:
                failed = variant.reason or "rejected"
                break
            arms[arm.id] = {
                "fen": variant.board.fen(),
                "position_id": constructed_id(variant.board),
                "changed": variant.changed,
            }
        if failed:
            rejected[failed] += 1
            continue
        per_group[group] += 1
        units.append(
            Unit(
                pair_id=f"U{len(units) + 1:05d}",
                position_id=row["position_id"],
                dataset_id=candidate.dataset_id,
                group_id=group,
                origin=str(row["origin"]),
                owner="w" if candidate.owner == chess.WHITE else "b",
                arms={arm.id: arms[arm.id] for arm in spec.arms},
                features={
                    "phase": round(float(row["phase"]), 4),
                    "openness_index": round(float(row["openness_index"]), 4),
                    "is_quiet": bool(row["is_quiet"]),
                    "material_signature": row["material_signature"],
                },
            )
        )
    exhausted = len(units) < wanted and not stopped_early
    return Draw(
        units=units,
        counts=counts,
        rejected=dict(sorted(rejected.items())),
        exhausted=exhausted,
        examined=examined,
    )
