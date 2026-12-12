# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Validated generation parameters (one model per dataset kind) and filter specs."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from mythlab.position_foundry.reader import PositionFilter

MAX_FEN_TEXT = 2_000_000
MAX_FEN_LINES = 50_000
Seed = Annotated[int, Field(default=0, ge=0, le=2**31 - 1)]


class FilterSpec(BaseModel):
    """Serialisable form of ``PositionFilter`` (API queries, transform datasets)."""

    model_config = ConfigDict(extra="forbid")

    origin: Literal["game_derived", "constructed", "random_legal", "imported_fen"] | None = None
    side_to_move: Literal["w", "b"] | None = None
    phase_min: float | None = Field(default=None, ge=0, le=1)
    phase_max: float | None = Field(default=None, ge=0, le=1)
    openness_min: float | None = Field(default=None, ge=0, le=1)
    openness_max: float | None = Field(default=None, ge=0, le=1)
    balance_min: int | None = Field(default=None, ge=-4000, le=4000)
    balance_max: int | None = Field(default=None, ge=-4000, le=4000)
    material_signature: str | None = Field(
        default=None, max_length=80, pattern=r"^[KQRBNPkqrbnp-]+$"
    )
    quiet_only: bool = False
    exclude_check: bool = False
    bishop_pair: Literal["white", "black", "either", "both", "none"] | None = None
    passed_pawns_min: int | None = Field(default=None, ge=0, le=16)
    quality_min: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def _ranges(self) -> FilterSpec:
        for lo, hi in (
            ("phase_min", "phase_max"),
            ("openness_min", "openness_max"),
            ("balance_min", "balance_max"),
        ):
            a, b = getattr(self, lo), getattr(self, hi)
            if a is not None and b is not None and a > b:
                raise ValueError(f"{lo} must not exceed {hi}")
        return self

    def to_filter(self) -> PositionFilter:
        return PositionFilter(**self.model_dump())


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")
    part_rows: int = Field(default=50_000, ge=100, le=500_000)


class PgnParams(_Base):
    """A PGN source: a file on the server (local mode, administrator) or an upload.

    Exactly one of ``path`` and ``upload_id`` is given. For an upload the
    service fills in the stored file's path before the job is queued, so the
    job itself always reads ``path``; public responses never show it.
    """

    kind: Literal["pgn"] = "pgn"
    path: str | None = Field(default=None, min_length=1, max_length=1024)
    upload_id: str | None = Field(default=None, min_length=4, max_length=40)
    max_games: int | None = Field(default=None, ge=1)
    skip_opening_plies: int = Field(default=10, ge=0, le=200)
    max_per_game: int = Field(default=4, ge=1, le=50)
    min_gap_plies: int = Field(default=4, ge=1, le=100)
    seed: Seed = 0

    @model_validator(mode="after")
    def _one_source(self) -> PgnParams:
        if self.path is None and self.upload_id is None:
            raise ValueError("a PGN dataset needs a file path or an uploaded file")
        return self


class RandomParams(_Base):
    kind: Literal["random"] = "random"
    games: int = Field(default=1_000, ge=1, le=1_000_000)
    min_plies: int = Field(default=10, ge=1, le=400)
    max_plies: int = Field(default=120, ge=1, le=400)
    max_per_game: int = Field(default=4, ge=1, le=50)
    seed: Seed = 0

    @model_validator(mode="after")
    def _plies_ordered(self) -> RandomParams:
        if self.min_plies > self.max_plies:
            raise ValueError("min_plies must not exceed max_plies")
        return self


class FenListParams(_Base):
    kind: Literal["fen_list"] = "fen_list"
    # The text is stored as input.fen in the dataset folder, never in the database.
    text: str = Field(min_length=1, max_length=MAX_FEN_TEXT, exclude=True)
    seed: Seed = 0


class TransformParams(_Base):
    """Derive a dataset by transforming (a filtered subset of) another dataset."""

    kind: Literal["transform"] = "transform"
    source_dataset_id: str = Field(min_length=4, max_length=40)
    transform: Literal["colour_swap"] = "colour_swap"
    filters: FilterSpec = Field(default_factory=FilterSpec)
    seed: Seed = 0


AnyParams = PgnParams | RandomParams | FenListParams | TransformParams
GenerationParams = Annotated[AnyParams, Field(discriminator="kind")]
