# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""ExperimentSpec version 1 (docs/architecture/DATA_MODEL.md, section 5).

Every model forbids unknown fields at every level, so a misspelt key is an
error rather than a silently ignored setting. Population filter keys are
checked against the registry in ``population.FILTERS``; each key there has a
written definition. ``canonical_json`` is the exact text that is hashed when an
experiment is locked: sorted keys, no insignificant whitespace, UTF-8.
"""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ArmId = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,15}$")]
PositionCheck = Literal["legal", "side_not_to_move_not_in_check", "no_hanging_substituted_piece"]
Origin = Literal["game_derived", "constructed", "random_legal", "imported_fen"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ReplacePiece(_Strict):
    """Replace the owner's pieces of one kind with another kind, on the same squares."""

    type: Literal["replace_piece"]
    piece: Literal["B"]
    with_: Literal["N"] = Field(alias="with")
    select: Literal["both", "one_of_pair"]
    # one_of_pair needs a rule; seeded_random avoids choosing the "worse bishop",
    # which would bias the comparison (methodology 3.1).
    rule: Literal["seeded_random"] | None = None

    @model_validator(mode="after")
    def _rule(self) -> ReplacePiece:
        if self.select == "one_of_pair" and self.rule is None:
            raise ValueError("select one_of_pair needs rule: seeded_random")
        if self.select == "both" and self.rule is not None:
            raise ValueError("select both takes no rule")
        return self


class RelocatePiece(_Strict):
    """Move one of the owner's pieces from a region to the nearest valid square of another."""

    type: Literal["relocate_piece"]
    piece: Literal["N"]
    from_region: Literal["rim"]
    to_region: Literal["centre"]
    rule: Literal["nearest_valid"]


Transform = Annotated[ReplacePiece | RelocatePiece, Field(discriminator="type")]


class Arm(_Strict):
    id: ArmId
    label: str = Field(min_length=1, max_length=120)
    transform: Transform | None = None


class Claim(_Strict):
    statement: str = Field(min_length=1, max_length=300)
    direction: Literal["greater", "less", "two_sided"]
    compare: tuple[ArmId, ArmId]


class Population(_Strict):
    datasets: list[str] = Field(min_length=1, max_length=10)
    origin: list[Origin] = Field(
        default_factory=lambda: list[Origin](["game_derived"]), min_length=1
    )
    filters: dict[str, Any] = Field(default_factory=dict)
    constructed_position_checks: list[PositionCheck] = Field(
        default_factory=lambda: list[PositionCheck](
            ["legal", "side_not_to_move_not_in_check", "no_hanging_substituted_piece"]
        )
    )

    @model_validator(mode="after")
    def _filters(self) -> Population:
        from mythlab.compiler.population import validate_filters  # noqa: PLC0415 - avoids a cycle

        self.filters = validate_filters(self.filters)
        if len(set(self.datasets)) != len(self.datasets):
            raise ValueError("population.datasets lists a dataset twice")
        if "legal" not in self.constructed_position_checks:
            raise ValueError("constructed_position_checks must include 'legal'")
        return self


class Evaluator(_Strict):
    kind: Literal["engine"]
    engine_profile_id: str = Field(min_length=4, max_length=40)


class Metric(_Strict):
    primary: Literal["expected_score"] = "expected_score"
    secondary: list[Literal["score_cp"]] = Field(
        default_factory=lambda: list[Literal["score_cp"]](["score_cp"])
    )


class Sample(_Strict):
    n_units: int = Field(ge=10, le=20_000)
    seed: int = Field(ge=0, le=2**63 - 1)
    max_units_per_group: int = Field(default=2, ge=1, le=50)


class Decision(_Strict):
    interval: float = Field(default=0.95, gt=0.5, lt=1.0)
    rope: tuple[float, float] = (-0.02, 0.02)
    allow_asymmetric_rope: bool = False
    min_units: int = Field(default=200, ge=10)
    subgroups: list[Literal["openness_band", "phase_band"]] = Field(default_factory=list)
    multiple_comparisons: Literal["holm", "bonferroni", "none"] = "holm"

    @model_validator(mode="after")
    def _rope(self) -> Decision:
        low, high = self.rope
        if not low < 0 < high:
            raise ValueError("rope must contain zero: [low, high] with low < 0 < high")
        if not self.allow_asymmetric_rope and abs(low + high) > 1e-12:
            raise ValueError("rope must be symmetric unless allow_asymmetric_rope is true")
        if high > 0.5:
            raise ValueError("rope wider than 0.5 expected-score points is meaningless")
        return self


class ExperimentSpec(_Strict):
    spec_version: Literal[1] = 1
    hypothesis_id: str = Field(pattern=r"^MYTH-\d{4,}$")
    title: str = Field(min_length=1, max_length=200)
    question: str = Field(default="", max_length=1000)
    template: str = Field(min_length=1, max_length=80)
    template_version: int = Field(ge=1)
    claim: Claim
    design: Literal["paired_counterfactual"] = "paired_counterfactual"
    arms: list[Arm] = Field(min_length=2, max_length=4)
    population: Population
    evaluator: Evaluator
    metric: Metric = Field(default_factory=Metric)
    sample: Sample
    decision: Decision = Field(default_factory=Decision)

    @model_validator(mode="after")
    def _consistency(self) -> ExperimentSpec:
        ids = [arm.id for arm in self.arms]
        if len(set(ids)) != len(ids):
            raise ValueError("arm IDs must be unique")
        originals = [arm.id for arm in self.arms if arm.transform is None]
        if len(originals) != 1:
            raise ValueError("exactly one arm must be the original position (transform: null)")
        a, b = self.claim.compare
        if a == b:
            raise ValueError("claim.compare needs two different arms")
        for arm_id in (a, b):
            if arm_id not in ids:
                raise ValueError(f"claim.compare refers to unknown arm {arm_id}")
        if self.decision.min_units > self.sample.n_units:
            raise ValueError("decision.min_units cannot exceed sample.n_units")
        return self

    @property
    def original_arm(self) -> str:
        return next(arm.id for arm in self.arms if arm.transform is None)


def spec_dict(spec: ExperimentSpec) -> dict[str, Any]:
    dumped: dict[str, Any] = spec.model_dump(mode="json", by_alias=True)
    return dumped


def canonical_json(spec: ExperimentSpec) -> str:
    return json.dumps(spec_dict(spec), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def spec_sha256(spec: ExperimentSpec) -> str:
    return hashlib.sha256(canonical_json(spec).encode("utf-8")).hexdigest()
