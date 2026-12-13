# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Versioned experiment templates (YAML files in ``templates/``).

A template fixes the design (arms and their transforms, fixed filters, checks)
and exposes a few parameters with allowed values. ``build_spec`` turns a
template, parameter values and the user's choices (datasets, engine profile,
sample size, seed) into a validated ``ExperimentSpec``. A template file never
changes once released; a changed design is a new version file, and specs
record the version they were built from.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from mythlab.compiler.spec import Arm, ExperimentSpec

TEMPLATE_DIR = Path(__file__).parent / "templates"

# Parameter values mapped to documented filters (methodology section 4).
OPENNESS = {
    "open": {"min": 0.60},
    "semi_open": {"min": 0.35, "max": 0.60},
    "closed": {"max": 0.35},
}
PHASE = {
    "opening": {"min": 0.8},
    "middlegame": {"min": 0.3, "max": 0.8},
    "endgame": {"max": 0.3},
}
DIRECTION_WORDS = {"greater": "higher than", "less": "lower than", "two_sided": "differently from"}


class TemplateError(ValueError):
    pass


class Parameter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    values: list[Any] = Field(min_length=1)
    default: Any


class Template(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    version: int = Field(ge=1)
    title: str
    principle: str
    description: str
    owner: str
    parameters: dict[str, Parameter]
    arms: list[Arm]
    compare: list[str] | None = None
    claim_statement: str
    fixed_filters: dict[str, Any]
    constructed_position_checks: list[str]
    # Real positions only: these templates change one thing in a real position.
    origins: list[Literal["game_derived", "imported_fen"]] = Field(
        default_factory=lambda: list[Literal["game_derived", "imported_fen"]](
            ["game_derived", "imported_fen"]
        )
    )

    def public(self) -> dict[str, Any]:
        return self.model_dump(mode="json", by_alias=True)

    def resolve(self, given: dict[str, Any] | None) -> dict[str, Any]:
        """Parameter values with defaults filled in; unknown names or values are errors."""
        given = dict(given or {})
        unknown = set(given) - set(self.parameters)
        if unknown:
            raise TemplateError(
                f"Unknown parameter(s) for {self.id}: {', '.join(sorted(unknown))}."
            )
        out: dict[str, Any] = {}
        for name, parameter in self.parameters.items():
            value = given.get(name, parameter.default)
            if value not in parameter.values:
                allowed = ", ".join(str(v) for v in parameter.values)
                raise TemplateError(f"Parameter '{name}' must be one of: {allowed}.")
            out[name] = value
        return out


@lru_cache(maxsize=1)
def _load() -> dict[tuple[str, int], Template]:
    found: dict[tuple[str, int], Template] = {}
    for path in sorted(TEMPLATE_DIR.glob("*.v*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        template = Template.model_validate(data)
        if path.name != f"{template.id}.v{template.version}.yaml":
            raise TemplateError(f"{path.name} does not match its id and version.")
        found[(template.id, template.version)] = template
    return found


def list_templates() -> list[Template]:
    return list(_load().values())


def get_template(template_id: str, version: int | None = None) -> Template:
    templates = _load()
    if version is None:
        versions = sorted(v for (tid, v) in templates if tid == template_id)
        if not versions:
            raise TemplateError(f"Unknown template '{template_id}'.")
        version = versions[-1]
    template = templates.get((template_id, version))
    if template is None:
        raise TemplateError(f"Unknown template '{template_id}' version {version}.")
    return template


def build_spec(
    template: Template,
    parameters: dict[str, Any] | None,
    *,
    hypothesis_id: str,
    title: str | None,
    question: str,
    datasets: list[str],
    engine_profile_id: str,
    n_units: int,
    seed: int,
    max_units_per_group: int = 2,
    min_units: int | None = None,
    origins: list[str] | None = None,
) -> ExperimentSpec:
    values = template.resolve(parameters)
    origins = list(origins or ["game_derived"])
    if not set(origins) <= set(template.origins):
        raise TemplateError(
            f"Template {template.id} accepts positions of origin {', '.join(template.origins)} only."
        )
    if "compare" in values:
        a, b = values["compare"].split("_vs_")
    elif template.compare:
        a, b = template.compare
    else:
        raise TemplateError(f"Template {template.id} does not say which arms to compare.")
    filters: dict[str, Any] = dict(template.fixed_filters)
    if values.get("openness", "any") != "any":
        filters["openness_index"] = OPENNESS[values["openness"]]
    if values.get("phase", "any") != "any":
        filters["phase"] = PHASE[values["phase"]]
    if values.get("queens", "any") != "any":
        filters["queens_on_board"] = values["queens"]
    if values.get("quiet") is True:
        filters["is_quiet"] = True
    if values.get("eval_window_cp", "none") != "none":
        filters["abs_eval_cp_max"] = int(values["eval_window_cp"])
    direction = values.get("direction", "greater")
    statement = template.claim_statement.format(
        a=a, b=b, direction_words=DIRECTION_WORDS[direction]
    )
    subgroups = ["phase_band"] + (
        ["openness_band"] if values.get("openness", "any") == "any" else []
    )
    spec = {
        "spec_version": 1,
        "hypothesis_id": hypothesis_id,
        "title": title or template.title,
        "question": question,
        "template": template.id,
        "template_version": template.version,
        "claim": {"statement": statement, "direction": direction, "compare": [a, b]},
        "design": "paired_counterfactual",
        "arms": [arm.model_dump(mode="json", by_alias=True) for arm in template.arms],
        "population": {
            "datasets": datasets,
            "origin": origins,
            "filters": filters,
            "constructed_position_checks": template.constructed_position_checks,
        },
        "evaluator": {"kind": "engine", "engine_profile_id": engine_profile_id},
        "metric": {"primary": "expected_score", "secondary": ["score_cp"]},
        "sample": {"n_units": n_units, "seed": seed, "max_units_per_group": max_units_per_group},
        "decision": {
            "interval": 0.95,
            "rope": [-0.02, 0.02],
            "min_units": min_units if min_units is not None else min(200, n_units),
            "subgroups": subgroups,
            "multiple_comparisons": "holm",
        },
    }
    return ExperimentSpec.model_validate(spec)


def check_against_template(spec: ExperimentSpec) -> None:
    """A spec edited by hand must still match its template's design."""
    template = get_template(spec.template, spec.template_version)
    if [a.model_dump(by_alias=True) for a in spec.arms] != [
        a.model_dump(by_alias=True) for a in template.arms
    ]:
        raise TemplateError(
            "The arms must stay as the template defines them; create a new template version instead."
        )
    for key, value in template.fixed_filters.items():
        if spec.population.filters.get(key) != value:
            raise TemplateError(f"Filter '{key}' is fixed by the template and must stay {value!r}.")
    if not set(spec.population.origin) <= set(template.origins):
        raise TemplateError(
            f"Template {template.id} accepts positions of origin {', '.join(template.origins)} only."
        )
    if list(spec.population.constructed_position_checks) != template.constructed_position_checks:
        raise TemplateError("The constructed-position checks are fixed by the template.")
