# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""From a run's trials to a classified result (methodology sections 5 to 8).

Pure functions: ``analyse`` takes the locked spec, the units (each with an
expected score per arm, from the side that owns the pieces) and the lock
report, and returns a JSON-ready result. Nothing here reads the database, so
the same input always gives the same output, which is what
``mythlab experiment reproduce`` relies on.

Pre-registered contrasts:

* C1, the stated principle: E(a) - E(b) for the claim's arms, read in the
  claim's direction. C1 is the primary contrast and gives the headline
  classification at the pre-registered interval level.
* C2, pair synergy, for the minor-piece template when BB, BN and NN are all
  arms: E(BB) - 2 E(BN) + E(NN), claimed positive (methodology 5.2).

The evaluation filter ``abs_eval_cp_max`` ("balanced positions only") needs
the engine, so it is applied here: a unit is kept only when its original
position scored within plus or minus that many centipawns and not as a forced
mate. Everything after, including the minimum sample size, counts kept units.

Secondary decisions (C2 and every subgroup cell) use intervals widened for
the number of secondary decisions when the spec asks for a correction
(Bonferroni intervals, the interval counterpart of Holm's procedure), and all
p-values are adjusted together as the spec says. Subgroups are read with the
primary contrast only.
"""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from mythlab.compiler.spec import ExperimentSpec
from mythlab.evidence import classify as cls
from mythlab.evidence import stats

METHOD_VERSION = 1
REPLICATES = 10_000
SUBGROUP_MIN_UNITS = 30
MAX_COUNTEREXAMPLES = 12
SIGNIFICANCE = 0.05

# Openness bands: EXPERIMENT_METHODOLOGY.md section 4 (open >= 0.60, closed < 0.35).
OPENNESS_BANDS = (("closed", 0.0, 0.35), ("semi_open", 0.35, 0.60), ("open", 0.60, 1.01))
# Phase bands, version 1 (section 4): share of non-pawn material left.
PHASE_BANDS = (("endgame", 0.0, 0.35), ("reduced", 0.35, 0.70), ("full", 0.70, 1.01))
BAND_DEFINITIONS = {
    "openness_band": {name: [low, min(high, 1.0)] for name, low, high in OPENNESS_BANDS},
    "phase_band": {name: [low, min(high, 1.0)] for name, low, high in PHASE_BANDS},
}


@dataclass
class Unit:
    pair_id: str
    group_id: str
    scores: dict[str, float]
    cps: dict[str, int | None] = field(default_factory=dict)
    mates: dict[str, int | None] = field(default_factory=dict)
    fens: dict[str, str] = field(default_factory=dict)
    features: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Contrast:
    id: str
    label: str
    weights: dict[str, int]
    direction: cls.Direction
    primary: bool

    def value(self, values: dict[str, float]) -> float:
        return sum(w * values[arm] for arm, w in self.weights.items())

    def cp(self, cps: dict[str, int | None]) -> float | None:
        if any(cps.get(arm) is None for arm in self.weights):
            return None
        return float(sum(w * (cps[arm] or 0) for arm, w in self.weights.items()))


def contrasts_for(spec: ExperimentSpec) -> list[Contrast]:
    a, b = spec.claim.compare
    out = [
        Contrast(
            id="C1",
            label=f"C1, the stated principle: {a} minus {b}",
            weights={a: 1, b: -1},
            direction=spec.claim.direction,
            primary=True,
        )
    ]
    arms = {arm.id for arm in spec.arms}
    if spec.template == "minor_piece_pair_substitution" and {"BB", "BN", "NN"} <= arms:
        out.append(
            Contrast(
                id="C2",
                label="C2, pair synergy: BB minus 2 BN plus NN",
                weights={"BB": 1, "BN": -2, "NN": 1},
                direction="greater",
                primary=False,
            )
        )
    return out


def band(value: float | None, bands: Sequence[tuple[str, float, float]]) -> str | None:
    if value is None:
        return None
    for name, low, high in bands:
        if low <= value < high:
            return name
    return None


def _rng(seed: int, *parts: str) -> random.Random:
    # String seeds are hashed with SHA-512 by random.Random: stable on every platform.
    return random.Random(":".join([str(seed), *parts]))  # noqa: S311 - reproducibility, not security


def measure(
    values: Sequence[float],
    groups: Sequence[str],
    *,
    level: float,
    rope: tuple[float, float],
    seed: int,
    key: str,
    replicates: int,
) -> dict[str, Any]:
    """Descriptive statistics, both intervals and both tests for one set of differences."""
    clustered = stats.Groups.of(values, groups)
    low, high = stats.bootstrap_interval(clustered, level, replicates, _rng(seed, key, "bootstrap"))
    credible = stats.bayesian_bootstrap(
        clustered, level, replicates, _rng(seed, key, "bayes"), rope
    )
    return {
        "descriptive": stats.describe(values),
        "games": len(clustered),
        "interval_level": level,
        "confidence_interval": [low, high],
        "credible": credible,
        "sign_flip": stats.sign_flip_test(clustered, replicates, _rng(seed, key, "sign_flip")),
        "wilcoxon": stats.wilcoxon(values),
    }


def _decision(
    m: dict[str, Any],
    *,
    min_units: int,
    rejected_share: float,
    rope: tuple[float, float],
    direction: cls.Direction,
) -> dict[str, object]:
    return cls.decide(
        n=int(m["descriptive"]["n"]),
        min_units=min_units,
        rejected_share=rejected_share,
        confidence=(m["confidence_interval"][0], m["confidence_interval"][1]),
        credible=(m["credible"]["low"], m["credible"]["high"]),
        rope=rope,
        direction=direction,
    )


def counterexamples(
    units: Sequence[Unit], contrast: Contrast, rope: tuple[float, float], mean: float
) -> list[dict[str, Any]]:
    """Units against the overall direction by more than the ROPE (methodology 8).

    Sorted by size, at most one per game, taken in turn from each material
    signature so the list is varied.
    """
    direction = contrast.direction
    if direction == "two_sided":
        direction = "greater" if mean >= 0 else "less"
    rope_low, rope_high = rope
    against = []
    for unit in units:
        d = contrast.value(unit.scores)
        if (direction == "greater" and d < rope_low) or (direction == "less" and d > rope_high):
            against.append((abs(d), d, unit))
    against.sort(key=lambda item: (-item[0], item[2].pair_id))
    by_signature: dict[str, list[tuple[float, Unit]]] = defaultdict(list)
    seen_groups: set[str] = set()
    for _, d, unit in against:
        if unit.group_id in seen_groups:
            continue
        seen_groups.add(unit.group_id)
        by_signature[str(unit.features.get("material_signature", ""))].append((d, unit))
    picked: list[tuple[float, Unit]] = []
    queues = [list(q) for q in by_signature.values()]
    while queues and len(picked) < MAX_COUNTEREXAMPLES:
        for queue in list(queues):
            picked.append(queue.pop(0))
            if not queue:
                queues.remove(queue)
            if len(picked) >= MAX_COUNTEREXAMPLES:
                break
    picked.sort(key=lambda item: (-abs(item[0]), item[1].pair_id))
    return [
        {
            "pair_id": unit.pair_id,
            "difference": d,
            "arms": {
                arm: {"fen": unit.fens.get(arm), "expected_score": unit.scores[arm]}
                for arm in contrast.weights
            },
            "material_signature": unit.features.get("material_signature"),
            "phase": unit.features.get("phase"),
            "openness_index": unit.features.get("openness_index"),
        }
        for d, unit in picked
    ]


def _arm_summaries(spec: ExperimentSpec, units: Sequence[Unit]) -> list[dict[str, Any]]:
    out = []
    for arm in spec.arms:
        scores = [u.scores[arm.id] for u in units]
        cps = [u.cps[arm.id] for u in units if u.cps.get(arm.id) is not None]
        out.append(
            {
                "id": arm.id,
                "label": arm.label,
                "mean_expected_score": sum(scores) / len(scores) if scores else None,
                "mean_score_cp": sum(c for c in cps if c is not None) / len(cps) if cps else None,
            }
        )
    return out


def _subgroups(
    spec: ExperimentSpec,
    units: Sequence[Unit],
    primary: Contrast,
    *,
    level: float,
    replicates: int,
) -> dict[str, list[dict[str, Any]]]:
    rope = spec.decision.rope
    out: dict[str, list[dict[str, Any]]] = {}
    for name in spec.decision.subgroups:
        bands, feature = (
            (OPENNESS_BANDS, "openness_index")
            if name == "openness_band"
            else (PHASE_BANDS, "phase")
        )
        cells = []
        for band_name, _, _ in bands:
            members = [u for u in units if band(u.features.get(feature), bands) == band_name]
            cell: dict[str, Any] = {"band": band_name, "n": len(members)}
            if len(members) >= 2:
                cell.update(
                    measure(
                        [primary.value(u.scores) for u in members],
                        [u.group_id for u in members],
                        level=level,
                        rope=rope,
                        seed=spec.sample.seed,
                        key=f"{name}:{band_name}",
                        replicates=replicates,
                    )
                )
                cell["decision"] = _decision(
                    cell,
                    min_units=SUBGROUP_MIN_UNITS,
                    rejected_share=0.0,
                    rope=rope,
                    direction=primary.direction,
                )
            else:
                cell["decision"] = {
                    "classification": cls.INSUFFICIENT,
                    "label": cls.LABELS[cls.INSUFFICIENT],
                    "reasons": [f"{len(members)} units in this band."],
                }
            cells.append(cell)
        out[name] = cells
    return out


def _secondary_count(spec: ExperimentSpec, contrasts: Sequence[Contrast]) -> int:
    bands = {"openness_band": len(OPENNESS_BANDS), "phase_band": len(PHASE_BANDS)}
    return sum(1 for c in contrasts if not c.primary) + sum(
        bands[name] for name in spec.decision.subgroups
    )


def _adjust_pvalues(
    contrasts: list[dict[str, Any]], subgroups: dict[str, list[dict[str, Any]]], correction: str
) -> None:
    """Add ``p_adjusted`` to every test, adjusting all of them together."""
    tests = [*contrasts] + [c for cells in subgroups.values() for c in cells if "sign_flip" in c]
    raw = [float(t["sign_flip"]["p"]) for t in tests]
    if correction == "holm":
        adjusted = stats.holm(raw)
    elif correction == "bonferroni":
        adjusted = [min(1.0, p * len(raw)) for p in raw]
    else:
        adjusted = raw
    for test, p in zip(tests, adjusted, strict=True):
        test["p_adjusted"] = p


def _budget_sensitivity(
    spec: ExperimentSpec,
    units: Sequence[Unit],
    contrast: Contrast,
    primary: dict[str, Any],
    *,
    rejected_share: float,
    replicates: int,
) -> dict[str, Any]:
    """The primary contrast again on the run at four times the node budget."""
    decision = spec.decision
    m = measure(
        [contrast.value(u.scores) for u in units],
        [u.group_id for u in units],
        level=decision.interval,
        rope=decision.rope,
        seed=spec.sample.seed,
        key="sensitivity_budget",
        replicates=replicates,
    )
    verdict = _decision(
        m,
        min_units=decision.min_units,
        rejected_share=rejected_share,
        rope=decision.rope,
        direction=contrast.direction,
    )
    return {
        "status": "run",
        "n": len(units),
        "mean": m["descriptive"].get("mean"),
        "confidence_interval": m["confidence_interval"],
        "credible": {k: m["credible"][k] for k in ("low", "high")},
        "decision": verdict,
        "agrees": verdict["classification"] == primary["decision"]["classification"],
    }


def apply_evaluation_filter(
    spec: ExperimentSpec, units: Sequence[Unit]
) -> tuple[list[Unit], dict[str, Any]]:
    """Keep units whose original position is balanced, if the spec asks for it."""
    window = spec.population.filters.get("abs_eval_cp_max")
    if window is None:
        return list(units), {"applied": False}
    original = spec.original_arm
    kept = []
    for unit in units:
        cp = unit.cps.get(original)
        if unit.mates.get(original) is None and cp is not None and abs(cp) <= int(window):
            kept.append(unit)
    return kept, {
        "applied": True,
        "abs_eval_cp_max": int(window),
        "units_before": len(units),
        "excluded": len(units) - len(kept),
    }


def analyse(
    spec: ExperimentSpec,
    units: Sequence[Unit],
    lock_report: dict[str, Any],
    *,
    expected_units: int,
    sensitivity_units: Sequence[Unit] | None = None,
    conditions: dict[str, Any] | None = None,
    replicates: int = REPLICATES,
) -> dict[str, Any]:
    decision = spec.decision
    rope = decision.rope
    level = decision.interval
    incomplete = expected_units - len(units)
    units, evaluation_filter = apply_evaluation_filter(spec, units)
    if sensitivity_units is not None:
        kept = {u.pair_id for u in units}
        sensitivity_units = [u for u in sensitivity_units if u.pair_id in kept]
    contrasts = contrasts_for(spec)
    secondary = _secondary_count(spec, contrasts)
    corrected = decision.multiple_comparisons != "none" and secondary > 0
    secondary_level = 1 - (1 - level) / secondary if corrected else level
    rejected_share = cls.validation_rejected_share(
        lock_report.get("rejected", {}), int(lock_report.get("units_drawn", expected_units))
    )
    groups = [u.group_id for u in units]
    results: list[dict[str, Any]] = []
    for contrast in contrasts:
        values = [contrast.value(u.scores) for u in units]
        this_level = level if contrast.primary else secondary_level
        m = measure(
            values, groups, level=this_level, rope=rope, seed=spec.sample.seed,
            key=contrast.id, replicates=replicates,
        )  # fmt: skip
        cps = [c for c in (contrast.cp(u.cps) for u in units) if c is not None]
        m.update(
            {
                "id": contrast.id,
                "label": contrast.label,
                "weights": contrast.weights,
                "direction": contrast.direction,
                "primary": contrast.primary,
                "mean_score_cp_difference": sum(cps) / len(cps) if cps else None,
                "units_with_cp": len(cps),
                "decision": _decision(
                    m,
                    min_units=decision.min_units,
                    rejected_share=rejected_share,
                    rope=rope,
                    direction=contrast.direction,
                ),
            }
        )
        results.append(m)
    primary_contrast = contrasts[0]
    primary = results[0]
    subgroups = _subgroups(
        spec, units, primary_contrast, level=secondary_level, replicates=replicates
    )

    _adjust_pvalues(results, subgroups, decision.multiple_comparisons)

    further: list[str] = []
    cells = [c["decision"]["classification"] for cs in subgroups.values() for c in cs]
    if cls.SUPPORTED in cells and cls.CONTRADICTED in cells:
        further.append("Pre-registered subgroups reach opposite classifications after correction.")

    sensitivity: dict[str, Any] = {
        "budget": {"status": "not_run"},
        "openness_thresholds": {
            "status": "not_run",
            "applies": "openness_index" in spec.population.filters,
            "note": "Shifting the openness thresholds by 0.1 needs units outside the locked "
            "draw; this analysis is not implemented yet.",
        },
    }
    if sensitivity_units is not None:
        sensitivity["budget"] = _budget_sensitivity(
            spec,
            sensitivity_units,
            primary_contrast,
            primary,
            rejected_share=rejected_share,
            replicates=replicates,
        )
        if not sensitivity["budget"]["agrees"]:
            further.append("The classification changes at four times the node budget.")

    notes = []
    p_raw = float(primary["sign_flip"]["p"])
    if primary["decision"]["classification"] == cls.NO_DIFFERENCE and p_raw < SIGNIFICANCE:
        notes.append(
            "Statistically detectable but practically negligible: the sign-flip test gives "
            f"p = {p_raw:.3g}, yet the whole interval lies inside the ROPE."
        )
    if incomplete > 0:
        notes.append(f"{incomplete} units lack an evaluation of some arm and are left out.")

    return {
        "method_version": METHOD_VERSION,
        "evidence_level": "E1",
        "n_units": len(units),
        "units_expected": expected_units,
        "classification": primary["decision"]["classification"],
        "label": primary["decision"]["label"],
        "further_investigation": {"flag": bool(further), "reasons": further},
        "rope": list(rope),
        "interval_level": level,
        "secondary_interval_level": secondary_level,
        "evaluation_filter": evaluation_filter,
        "validation": {
            "rejected_share": rejected_share,
            "rejected": lock_report.get("rejected", {}),
        },
        "arms": _arm_summaries(spec, units),
        "contrasts": results,
        "subgroups": subgroups,
        "sensitivity": sensitivity,
        "counterexamples": counterexamples(
            units, primary_contrast, rope, float(primary["descriptive"].get("mean") or 0.0)
        ),
        "conditions": conditions or {},
        "notes": notes,
    }


def method(spec: ExperimentSpec, replicates: int = REPLICATES) -> dict[str, Any]:
    """Everything needed to repeat the analysis exactly, stored beside its result."""
    return {
        "method_version": METHOD_VERSION,
        "metric": "expected_score",
        "perspective": "side that owns the pieces under study",
        "contrasts": [
            {"id": c.id, "weights": c.weights, "direction": c.direction, "primary": c.primary}
            for c in contrasts_for(spec)
        ],
        "interval_level": spec.decision.interval,
        "rope": list(spec.decision.rope),
        "min_units": spec.decision.min_units,
        "multiple_comparisons": spec.decision.multiple_comparisons,
        "subgroups": list(spec.decision.subgroups),
        "subgroup_min_units": SUBGROUP_MIN_UNITS,
        "bands": BAND_DEFINITIONS,
        "bootstrap": {"replicates": replicates, "resampling": "games (cluster bootstrap)"},
        "bayesian_bootstrap": {
            "replicates": replicates,
            "weights": "Dirichlet(1, ..., 1) on games",
        },
        "sign_flip": {
            "replicates": replicates,
            "flipping": "games",
            "exact_up_to_games": stats.EXACT_SIGN_FLIP_GROUPS,
        },
        "wilcoxon": {"zeros": "dropped", "exact_up_to": stats.EXACT_WILCOXON_N},
        "seed": spec.sample.seed,
        "seed_derivation": "random.Random('<seed>:<test key>:<method>') per test",
        "max_rejected_share": cls.MAX_REJECTED_SHARE,
        "max_counterexamples": MAX_COUNTEREXAMPLES,
    }
