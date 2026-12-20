# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""What of an analysis may appear in a published report: an explicit allow-list.

``mythlab publish`` copies an experiment's latest analysis into its static
report through ``published_analysis``. Every key is named in the schemas
below; anything else in the stored result is dropped, so a field added to the
analysis later never reaches the public site by accident. Values must be
plain numbers, booleans or short strings.

Engine options are copied only when their name says nothing about files and
their value is a number, a boolean or a short word, because options such as
``SyzygyPath`` hold paths on the lab owner's computer.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

from mythlab.database.models import AnalysisRecord

_KEY = re.compile(r"^[A-Za-z0-9_]{1,40}$")
_WORD = re.compile(r"^[A-Za-z0-9 ._+-]{0,40}$")
_PATHISH_OPTION = re.compile(r"path|file|dir|log|book", re.IGNORECASE)
MAX_TEXT = 600

Schema = Any  # None (scalar), dict of key -> Schema, ("list", Schema) or ("map", Schema)

_DECISION = {"classification": None, "label": None, "reasons": ("list", None),
             "by_confidence_interval": None, "by_credible_interval": None}  # fmt: skip
_DESCRIPTIVE = {
    "n": None, "mean": None, "median": None, "sd": None, "min": None, "max": None, "dz": None,
    "histogram": {"start": None, "width": None, "counts": ("list", None)},
}  # fmt: skip
_CREDIBLE = {"mean": None, "low": None, "high": None, "p_above_rope": None,
             "p_inside_rope": None, "p_below_rope": None}  # fmt: skip
_MEASURED = {
    "descriptive": _DESCRIPTIVE,
    "games": None,
    "interval_level": None,
    "confidence_interval": ("list", None),
    "credible": _CREDIBLE,
    "sign_flip": {"p": None, "method": None, "replicates": None},
    "wilcoxon": {"statistic": None, "p": None, "n": None, "method": None},
    "p_adjusted": None,
}
RESULTS: Schema = {
    "method_version": None,
    "evidence_level": None,
    "n_units": None,
    "units_expected": None,
    "classification": None,
    "label": None,
    "further_investigation": {"flag": None, "reasons": ("list", None)},
    "rope": ("list", None),
    "interval_level": None,
    "secondary_interval_level": None,
    "evaluation_filter": {
        "applied": None,
        "abs_eval_cp_max": None,
        "units_before": None,
        "excluded": None,
    },
    "validation": {"rejected_share": None, "rejected": ("map", None)},
    "arms": (
        "list",
        {"id": None, "label": None, "mean_expected_score": None, "mean_score_cp": None},
    ),
    "contrasts": (
        "list",
        {
            **_MEASURED,
            "id": None,
            "label": None,
            "weights": ("map", None),
            "direction": None,
            "primary": None,
            "mean_score_cp_difference": None,
            "units_with_cp": None,
            "decision": _DECISION,
        },
    ),
    "subgroups": ("map", ("list", {**_MEASURED, "band": None, "n": None, "decision": _DECISION})),
    "sensitivity": {
        "budget": {
            "status": None,
            "n": None,
            "mean": None,
            "confidence_interval": ("list", None),
            "credible": {"low": None, "high": None},
            "decision": _DECISION,
            "agrees": None,
        },
        "openness_thresholds": {"status": None, "applies": None, "note": None},
    },
    "counterexamples": (
        "list",
        {
            "pair_id": None,
            "difference": None,
            "arms": ("map", {"fen": None, "expected_score": None}),
            "material_signature": None,
            "phase": None,
            "openness_index": None,
        },
    ),
    "conditions": {
        "datasets": ("list", None),
        "origin": ("list", None),
        "filters": ("map", None),
        "evaluator": {
            "kind": None,
            "engine": None,
            "binary_sha256": None,
            "limit_type": None,
            "limit_value": None,
            "threads": None,
            "hash_mb": None,
            "multipv": None,
        },
        "wdl_sources": ("list", None),
        "trials_stopped_by_time_cap": None,
        "run_id": None,
        "run_finished_at": None,
    },
    "notes": ("list", None),
}
METHOD: Schema = {
    "method_version": None,
    "interval_level": None,
    "rope": ("list", None),
    "multiple_comparisons": None,
    "subgroup_min_units": None,
    "bands": ("map", ("map", ("list", None))),
    "bootstrap": {"replicates": None, "resampling": None},
    "bayesian_bootstrap": {"replicates": None, "weights": None},
    "sign_flip": {"replicates": None, "flipping": None, "exact_up_to_games": None},
    "wilcoxon": {"zeros": None, "exact_up_to": None},
    "seed": None,
}


def _scalar(value: Any) -> Any:
    if value is None or isinstance(value, bool | int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        return value[:MAX_TEXT]
    return None


def copy(value: Any, schema: Schema) -> Any:
    """``value`` restricted to ``schema``; unknown keys and non-scalar leaves are dropped."""
    if schema is None:
        return _scalar(value)
    if isinstance(schema, tuple):
        kind, inner = schema
        if kind == "list":
            return [copy(v, inner) for v in value] if isinstance(value, list) else []
        if kind == "map":
            if not isinstance(value, dict):
                return {}
            return {str(k): copy(v, inner) for k, v in value.items() if _KEY.fullmatch(str(k))}
        raise ValueError(f"unknown schema kind {kind}")
    if not isinstance(value, dict):
        return None
    return {key: copy(value[key], sub) for key, sub in schema.items() if key in value}


def safe_options(options: Any) -> dict[str, Any]:
    """Engine options that cannot carry a path: no file-like names, plain values only."""
    if not isinstance(options, dict):
        return {}
    out: dict[str, Any] = {}
    for name, value in options.items():
        if not _KEY.fullmatch(str(name)) or _PATHISH_OPTION.search(str(name)):
            continue
        if isinstance(value, bool | int) or (isinstance(value, str) and _WORD.fullmatch(value)):
            out[str(name)] = value
    return out


def published_analysis(record: AnalysisRecord) -> dict[str, Any]:
    """The allow-listed analysis for a static report."""
    results = json.loads(record.results_json)
    out = copy(results, RESULTS)
    evaluator = (results.get("conditions") or {}).get("evaluator") or {}
    out.setdefault("conditions", {}).setdefault("evaluator", {})["options_sent"] = safe_options(
        evaluator.get("options_sent")
    )
    return {
        "analysis": {
            "id": record.id,
            "created_at": record.created_at.isoformat(timespec="seconds"),
            "code_version": record.code_version,
            "run_id": record.run_id,
            "sensitivity_run_id": record.sensitivity_run_id,
        },
        "method": copy(json.loads(record.method_json), METHOD),
        "results": out,
    }
