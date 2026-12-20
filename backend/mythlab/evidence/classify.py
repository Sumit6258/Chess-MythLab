# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""The decision rule (EXPERIMENT_METHODOLOGY.md, section 7), exactly as written.

An interval is compared with the pre-registered region of practical
equivalence (ROPE) in the claimed direction. The confidence interval and the
credible interval are both classified; a firm classification needs them to
agree, otherwise the result is Inconclusive. Insufficient samples comes first
and overrides everything.

The words "true", "false", "proven" and "debunked" never appear.
"""

from __future__ import annotations

from typing import Literal

Direction = Literal["greater", "less", "two_sided"]

SUPPORTED = "supported"
CONTRADICTED = "contradicted"
NO_DIFFERENCE = "no_meaningful_difference"
INCONCLUSIVE = "inconclusive"
INSUFFICIENT = "insufficient_samples"

LABELS = {
    SUPPORTED: "Supported in tested conditions",
    CONTRADICTED: "Contradicted in tested conditions",
    NO_DIFFERENCE: "No meaningful difference observed",
    INCONCLUSIVE: "Inconclusive",
    INSUFFICIENT: "Insufficient samples",
}
FURTHER_INVESTIGATION = "Requires further investigation"
MAX_REJECTED_SHARE = 0.30
# Rejections that are not validation failures: the per-game limit and
# positions the transform does not apply to (methodology 7, "rejected by validation").
NOT_VALIDATION = frozenset({"group_limit", "not_applicable"})


def classify_interval(
    low: float, high: float, rope: tuple[float, float], direction: Direction
) -> str:
    """Where an interval lies relative to the ROPE, read in the claimed direction."""
    rope_low, rope_high = rope
    above = low > rope_high
    below = high < rope_low
    inside = low >= rope_low and high <= rope_high
    if inside:
        return NO_DIFFERENCE
    if direction == "greater":
        return SUPPORTED if above else CONTRADICTED if below else INCONCLUSIVE
    if direction == "less":
        return SUPPORTED if below else CONTRADICTED if above else INCONCLUSIVE
    # Two-sided claim ("the arms differ"): a whole interval outside the ROPE on
    # either side supports it; nothing can contradict it except equivalence.
    return SUPPORTED if above or below else INCONCLUSIVE


def validation_rejected_share(rejected: dict[str, int], units_drawn: int) -> float:
    failed = sum(v for k, v in rejected.items() if k not in NOT_VALIDATION)
    candidates = failed + units_drawn
    return failed / candidates if candidates else 0.0


def decide(
    *,
    n: int,
    min_units: int,
    rejected_share: float,
    confidence: tuple[float, float],
    credible: tuple[float, float],
    rope: tuple[float, float],
    direction: Direction,
) -> dict[str, object]:
    """The classification of one contrast, with the reasons behind it."""
    reasons: list[str] = []
    by_confidence = classify_interval(*confidence, rope, direction)
    by_credible = classify_interval(*credible, rope, direction)
    if n < min_units:
        reasons.append(f"{n} units analysed, below the pre-registered minimum of {min_units}.")
    if rejected_share > MAX_REJECTED_SHARE:
        reasons.append(
            f"{rejected_share:.0%} of candidate units were rejected by validation "
            f"(more than {MAX_REJECTED_SHARE:.0%})."
        )
    if reasons:
        result = INSUFFICIENT
    elif by_confidence != by_credible:
        result = INCONCLUSIVE
        reasons.append(
            f"The confidence interval reads {LABELS[by_confidence].lower()} but the credible "
            f"interval reads {LABELS[by_credible].lower()}; a firm classification needs both."
        )
    else:
        result = by_confidence
    return {
        "classification": result,
        "label": LABELS[result],
        "by_confidence_interval": by_confidence,
        "by_credible_interval": by_credible,
        "reasons": reasons,
    }
