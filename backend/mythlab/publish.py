# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Static research catalogue for the public website.

The public site is a set of static files: it has no API and no database. What
it shows about datasets and experiments comes from JSON files that the lab
owner generates here, from the local research lab, and commits on purpose:

    <output>/catalogue.json             every published dataset and experiment
    <output>/experiments/<id>.json      one read-only report per experiment

Publishing is explicit and conservative:

* Only the dataset and experiment IDs named are published. The output is the
  complete published set, so running the same command again gives the same
  files, and an ID left out is removed from the site (its report file too).
* Datasets owned by a user account are never published, only the lab's own
  (owner "local") and curated ones (owner "public").
* A dataset needs a recorded source and licence (its provenance); a
  synthetic dataset has no outside source and needs --allow-synthetic.
* A dataset whose licence is marked not cleared (games imported from the
  Chess.com Published-Data API, and anything derived from them) is refused.
* Experiments must be locked. Drafts change, so they are never published.
* An experiment's datasets must be published with it.
* Every field is copied from an allow-list, never by dumping a record, so
  storage paths, engine paths, account IDs and parameters that name files
  cannot leak. The result is scanned for absolute paths as a last check.
* The first publication date of each item is kept on later runs.
* Files are written atomically: a failed run leaves the old catalogue intact.

No results are invented: experiments that have not been measured are
published as awaiting evaluation, with no evidence fields at all. An analysed
experiment carries its latest stored analysis (Evidence Engine), copied
through the allow-list in ``mythlab.evidence.publishing``; the analysis is
never recomputed here.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

import mythlab
from mythlab.access.principal import LOCAL_OWNER, PUBLIC_OWNER
from mythlab.config import Settings
from mythlab.database.models import DatasetRecord, ExperimentRecord
from mythlab.evidence.publishing import published_analysis
from mythlab.evidence.service import latest_analysis
from mythlab.sources.provenance import is_not_cleared

CATALOGUE_FORMAT = "chess-mythlab-research-catalogue"
REPORT_FORMAT = "chess-mythlab-experiment-report"
FORMAT_VERSION = 1  # catalogue.json
# Report format 2 adds the analysis (results, method and where they came from).
REPORT_FORMAT_VERSION = 2
CATALOGUE_FILE = "catalogue.json"
REPORTS_DIR = "experiments"
PUBLISHABLE_OWNERS = frozenset({LOCAL_OWNER, PUBLIC_OWNER})

ORIGIN_TYPES = {
    "pgn": "real_games",
    "fen_list": "imported_positions",
    "random": "synthetic",
    "transform": "derived",
}

_ID = re.compile(r"^[A-Za-z0-9._-]{1,40}$")
# Unix absolute paths with at least two parts, home-relative paths, Windows drive and UNC paths.
_PATH_LIKE = re.compile(r"(?:^|[\s\"'(=:,])(?:/[^\s/\"']+/[^\s\"']*|~/\S+|[A-Za-z]:\\\S*|\\\\\S+)")


class PublishError(ValueError):
    pass


@dataclass(slots=True)
class PublishPlan:
    catalogue: dict[str, Any]
    reports: dict[str, dict[str, Any]] = field(default_factory=dict)
    removed_reports: list[str] = field(default_factory=list)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _read_existing(output: Path) -> dict[str, Any]:
    path = output / CATALOGUE_FILE
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PublishError(f"The existing {CATALOGUE_FILE} cannot be read: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != CATALOGUE_FORMAT:
        raise PublishError(
            f"{path.name} in the output folder is not a Chess MythLab research catalogue; "
            "choose the site's research folder"
        )
    return data


def _first_published(existing: dict[str, Any], section: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in existing.get(section, []) or []:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            published = item.get("published_at")
            if isinstance(published, str):
                out[item["id"]] = published
    return out


def _manifest(settings: Settings, dataset: DatasetRecord) -> dict[str, Any]:
    from mythlab.position_foundry.service import availability  # noqa: PLC0415

    avail = availability(settings, dataset)
    if not avail.available or avail.path is None:
        return {}
    try:
        data = json.loads((avail.path / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _text(value: Any, limit: int = 2000) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()[:limit]


def _dataset_entry(
    settings: Settings,
    dataset: DatasetRecord,
    by_id: dict[str, DatasetRecord],
    *,
    allow_synthetic: bool,
    published_at: str,
) -> dict[str, Any]:
    if dataset.owner_id not in PUBLISHABLE_OWNERS:
        raise PublishError(
            f"Dataset {dataset.id} belongs to a user account and is never published."
        )
    if dataset.status != "available":
        raise PublishError(f"Dataset {dataset.id} is {dataset.status}, not available.")
    origin = ORIGIN_TYPES.get(dataset.kind)
    if origin is None:
        raise PublishError(f"Dataset {dataset.id} has an unknown kind ({dataset.kind}).")

    provenance: dict[str, Any] = (
        json.loads(dataset.provenance_json) if dataset.provenance_json else {}
    )
    if origin == "synthetic" and not allow_synthetic:
        raise PublishError(
            f"Dataset {dataset.id} is synthetic (generated positions). "
            "Publish it only on purpose, with --allow-synthetic."
        )
    if origin == "derived":
        parent = by_id.get(dataset.parent_dataset_id or "")
        if parent is None:
            raise PublishError(
                f"Dataset {dataset.id} is derived from {dataset.parent_dataset_id}; publish that dataset too."
            )
        if not provenance and parent.provenance_json:
            provenance = json.loads(parent.provenance_json)
    if origin != "synthetic" and not (
        _text(provenance.get("source_name")) and _text(provenance.get("licence"))
    ):
        raise PublishError(
            f"Dataset {dataset.id} has no recorded source and licence. Only datasets whose origin is "
            "documented are published (record --source-name and --licence when creating it)."
        )

    if is_not_cleared(provenance):
        raise PublishError(
            f"Dataset {dataset.id} comes from {_text(provenance.get('source_name')) or 'a source'} "
            "that grants no licence to redistribute its games, so it stays in the local lab and "
            "is never published."
        )

    manifest = _manifest(settings, dataset)
    stats = manifest.get("stats")
    source_input = stats.get("input") if isinstance(stats, dict) else None
    input_sha = source_input.get("sha256") if isinstance(source_input, dict) else None
    processed = manifest.get("units_processed")
    return {
        "id": dataset.id,
        "name": dataset.name,
        "origin_type": origin,
        "source": _text(provenance.get("source_name"), 200)
        or ("Generated by Chess MythLab" if origin == "synthetic" else None),
        "source_url": _text(provenance.get("source_url"), 500),
        "licence": _text(provenance.get("licence"), 100),
        "source_date": _text(provenance.get("source_date"), 40),
        "processing": _text(provenance.get("processing")),
        "notes": _text(provenance.get("notes")),
        "position_count": dataset.row_count,
        "game_count": processed if dataset.kind == "pgn" and isinstance(processed, int) else None,
        "seed": dataset.seed,
        "derived_from": dataset.parent_dataset_id if origin == "derived" else None,
        "input_sha256": input_sha
        if isinstance(input_sha, str) and re.fullmatch(r"[0-9a-f]{64}", input_sha)
        else None,
        "created_at": _iso(dataset.created_at),
        "published_at": published_at,
        "report": None,
    }


def _arm(arm: Any) -> dict[str, Any]:
    if not isinstance(arm, dict):
        return {}
    return {"id": str(arm.get("id", "")), "label": str(arm.get("label", ""))}


def _pick(source: Any, keys: tuple[str, ...]) -> dict[str, Any]:
    if not isinstance(source, dict):
        return {}
    return {k: source[k] for k in keys if k in source}


def _experiment_report(
    session: Session, experiment: ExperimentRecord, published_at: str
) -> dict[str, Any]:
    from sqlalchemy import select  # noqa: PLC0415

    from mythlab.database.models import ExperimentPositionRecord  # noqa: PLC0415

    spec = json.loads(experiment.spec_json)
    lock = json.loads(experiment.lock_report_json) if experiment.lock_report_json else {}
    rows = session.scalars(
        select(ExperimentPositionRecord)
        .where(ExperimentPositionRecord.experiment_id == experiment.id)
        .order_by(ExperimentPositionRecord.id)
    ).all()
    population = spec.get("population") if isinstance(spec.get("population"), dict) else {}
    evaluator = lock.get("evaluator") if isinstance(lock.get("evaluator"), dict) else {}
    latest = latest_analysis(session, experiment.id)
    evidence = published_analysis(latest) if latest else None
    return {
        "format": REPORT_FORMAT,
        "format_version": REPORT_FORMAT_VERSION,
        "id": experiment.id,
        "hypothesis_id": experiment.hypothesis_id,
        "version": experiment.version,
        "title": experiment.title,
        "question": experiment.question_text,
        "status": "evaluated" if evidence else "awaiting_evaluation",
        "published_at": published_at,
        "locked_at": _iso(experiment.locked_at),
        "spec_sha256": experiment.spec_sha256,
        "template": {"id": experiment.template_id, "version": experiment.template_version},
        "design": spec.get("design"),
        "claim": _pick(spec.get("claim"), ("statement", "compare", "direction")),
        "arms": [_arm(a) for a in spec.get("arms", []) if isinstance(a, dict)],
        "metric": _pick(spec.get("metric"), ("primary", "secondary")),
        "decision": _pick(
            spec.get("decision"),
            ("interval", "rope", "min_units", "multiple_comparisons", "subgroups"),
        ),
        "sample": _pick(spec.get("sample"), ("n_units", "seed", "max_units_per_group")),
        "population": {
            "datasets": [d for d in population.get("datasets", []) if isinstance(d, str)],
            "origin": [o for o in population.get("origin", []) if isinstance(o, str)],
            "filters": population.get("filters")
            if isinstance(population.get("filters"), dict)
            else {},
            "constructed_position_checks": [
                c for c in population.get("constructed_position_checks", []) if isinstance(c, str)
            ],
        },
        "evaluator": {k: str(v) for k, v in _pick(evaluator, ("engine", "profile")).items()},
        "lock_report": _pick(
            lock,
            (
                "units_requested",
                "units_drawn",
                "candidates_examined",
                "exhausted_population",
                "counts",
                "rejected",
            ),
        ),
        "unit_count": experiment.unit_count,
        "positions": [
            {
                "pair_id": r.pair_id,
                "arm": r.arm,
                "fen": r.fen,
                "position_id": r.position_id,
                "origin": r.origin,
            }
            for r in rows
        ],
        "results": evidence["results"] if evidence else None,
        "method": evidence["method"] if evidence else None,
        "analysis": evidence["analysis"] if evidence else None,
    }


def _scan_for_paths(value: Any, where: str, settings: Settings) -> None:
    private = [str(p) for p in (settings.data_dir, settings.db_path, settings.scratch_dir) if p]
    private.append(str(Path.home()))

    def visit(item: Any, at: str) -> None:
        if isinstance(item, dict):
            for key, child in item.items():
                visit(child, f"{at}.{key}")
        elif isinstance(item, list):
            for index, child in enumerate(item):
                visit(child, f"{at}[{index}]")
        elif isinstance(item, str):
            # A FEN contains slashes but no spaces before them and no path-like parts.
            if at.endswith(".fen"):
                return
            if _PATH_LIKE.search(item) or any(p and p != "/" and p in item for p in private):
                raise PublishError(
                    f"Refusing to publish: {where}{at} looks like a file-system path."
                )

    visit(value, "")


def _publishable_experiment(
    session: Session, exp_id: str, datasets: dict[str, DatasetRecord]
) -> ExperimentRecord:
    exp = session.get(ExperimentRecord, exp_id)
    if exp is None:
        raise PublishError(f"No experiment {exp_id}.")
    if exp.owner_id not in PUBLISHABLE_OWNERS:
        raise PublishError(f"Experiment {exp_id} belongs to a user account and is never published.")
    if exp.status != "locked":
        raise PublishError(
            f"Experiment {exp_id} is a {exp.status}; only locked experiments are published."
        )
    spec = json.loads(exp.spec_json)
    population = spec.get("population") if isinstance(spec.get("population"), dict) else {}
    missing = [d for d in population.get("datasets", []) if d not in datasets]
    if missing:
        raise PublishError(
            f"Experiment {exp_id} uses dataset(s) {', '.join(missing)}; "
            "publish them with it (--dataset)."
        )
    return exp


def plan_publication(
    session: Session,
    settings: Settings,
    output: Path,
    dataset_ids: list[str],
    experiment_ids: list[str],
    *,
    allow_synthetic: bool = False,
) -> PublishPlan:
    """Work out the complete published set without writing anything."""
    for item in [*dataset_ids, *experiment_ids]:
        if not _ID.fullmatch(item):
            raise PublishError(f"Not a valid ID: {item!r}")
    if len(set(dataset_ids)) != len(dataset_ids) or len(set(experiment_ids)) != len(experiment_ids):
        raise PublishError("An ID was given twice.")

    existing = _read_existing(output)
    first_ds = _first_published(existing, "datasets")
    first_exp = _first_published(existing, "experiments")
    now = _now()

    datasets: dict[str, DatasetRecord] = {}
    for ds_id in dataset_ids:
        record = session.get(DatasetRecord, ds_id)
        if record is None:
            raise PublishError(f"No dataset {ds_id}.")
        datasets[ds_id] = record

    experiments = [_publishable_experiment(session, exp_id, datasets) for exp_id in experiment_ids]

    entries = [
        _dataset_entry(
            settings,
            ds,
            datasets,
            allow_synthetic=allow_synthetic,
            published_at=first_ds.get(ds.id, now),
        )
        for ds in datasets.values()
    ]

    plan = PublishPlan(catalogue={})
    summaries = []
    for exp in experiments:
        report = _experiment_report(session, exp, first_exp.get(exp.id, now))
        plan.reports[exp.id] = report
        summaries.append(
            {
                "id": exp.id,
                "hypothesis_id": exp.hypothesis_id,
                "version": exp.version,
                "title": exp.title,
                "question": exp.question_text,
                "status": report["status"],
                **(
                    {
                        "classification": report["results"]["classification"],
                        "label": report["results"]["label"],
                        "further_investigation": report["results"]["further_investigation"]["flag"],
                    }
                    if report["results"]
                    else {}
                ),
                "unit_count": exp.unit_count,
                "datasets": report["population"]["datasets"],
                "locked_at": report["locked_at"],
                "published_at": report["published_at"],
                "report": f"{REPORTS_DIR}/{exp.id}.json",
            }
        )

    plan.catalogue = {
        "format": CATALOGUE_FORMAT,
        "format_version": FORMAT_VERSION,
        "generated_at": now,
        "software": f"Chess MythLab {mythlab.__version__}",
        "datasets": sorted(entries, key=lambda e: e["id"]),
        "experiments": sorted(summaries, key=lambda e: e["id"]),
    }
    _scan_for_paths(plan.catalogue, CATALOGUE_FILE, settings)
    for exp_id, report in plan.reports.items():
        _scan_for_paths(report, f"{REPORTS_DIR}/{exp_id}.json", settings)

    reports_dir = output / REPORTS_DIR
    if reports_dir.is_dir():
        plan.removed_reports = sorted(
            p.name
            for p in reports_dir.iterdir()
            if p.is_file()
            and p.suffix == ".json"
            and p.stem not in plan.reports
            and _ID.fullmatch(p.stem)
        )
    return plan


def _write_json_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, indent=2, ensure_ascii=False, sort_keys=False) + "\n"
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        Path(tmp).chmod(0o644)  # mkstemp creates 0600; these files are meant to be served
        Path(tmp).replace(path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_publication(output: Path, plan: PublishPlan) -> None:
    """Write the reports, then the catalogue that points at them, then remove stale reports."""
    for exp_id, report in plan.reports.items():
        _write_json_atomic(output / REPORTS_DIR / f"{exp_id}.json", report)
    _write_json_atomic(output / CATALOGUE_FILE, plan.catalogue)
    for name in plan.removed_reports:
        (output / REPORTS_DIR / name).unlink(missing_ok=True)
