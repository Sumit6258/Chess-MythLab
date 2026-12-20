# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""``mythlab experiment ...``: the experiment builder from the command line.

These commands run in-process, like the rest of the local command line, and
see every experiment. Locking and verification print progress and stop
cleanly on Ctrl+C; nothing is written until a lock's draw is complete.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from mythlab.config import Settings

if TYPE_CHECKING:
    from sqlalchemy.orm import Session, sessionmaker

    from mythlab.database.models import ExperimentRecord

ExitCode = int


def _factory(settings: Settings) -> sessionmaker[Session]:
    from mythlab.database import make_engine, make_session_factory, upgrade_database  # noqa: PLC0415

    upgrade_database(settings)
    return make_session_factory(make_engine(settings))


def _fail(message: object) -> ExitCode:
    print(f"error: {message}", file=sys.stderr)
    return 1


def _print_json(value: Any) -> None:
    print(json.dumps(value, indent=2, sort_keys=True, default=str))


def _record(session: Session, experiment_id: str) -> ExperimentRecord:
    from mythlab.compiler.service import ExperimentError  # noqa: PLC0415
    from mythlab.database.models import ExperimentRecord  # noqa: PLC0415

    record = session.get(ExperimentRecord, experiment_id)
    if record is None:
        raise ExperimentError(f"Experiment {experiment_id} does not exist.")
    return record


def _value(text: str) -> Any:
    """Template parameter values: booleans and integers are typed, the rest are words."""
    if text.lower() in {"true", "false"}:
        return text.lower() == "true"
    try:
        return int(text)
    except ValueError:
        return text


def _parameters(pairs: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for pair in pairs:
        name, sep, value = pair.partition("=")
        if not sep or not name:
            raise ValueError(f"--param expects NAME=VALUE, got {pair!r}")
        out[name.strip()] = _value(value.strip())
    return out


def _progress(label: str) -> Any:
    last = [-1]

    def step(done: int, wanted: int) -> None:
        if done != last[0] and (done % 50 == 0 or done == wanted):
            last[0] = done
            print(f"\r{label}: {done:,}/{wanted:,} units", end="", file=sys.stderr, flush=True)

    return step


def _errors() -> tuple[type[Exception], ...]:
    from mythlab.compiler.service import ExperimentError  # noqa: PLC0415
    from mythlab.database.models import ExperimentLockedError  # noqa: PLC0415

    return (ExperimentError, ExperimentLockedError, ValueError)


# ------------------------------------------------------------------ commands


def cmd_templates(_args: argparse.Namespace, _settings: Settings) -> ExitCode:
    from mythlab.compiler.templates import list_templates  # noqa: PLC0415

    for t in list_templates():
        print(f"  {t.id} v{t.version}  {t.title}")
        print(f"      principle: {t.principle}")
        params = ", ".join(f"{k}={p.default}" for k, p in t.parameters.items())
        print(f"      parameters (defaults): {params}")
    return 0


def cmd_parse(args: argparse.Namespace, _settings: Settings) -> ExitCode:
    from mythlab.compiler.extract import parse_question  # noqa: PLC0415

    result = parse_question(args.text)
    _print_json(result.public())
    return 0 if result.template else 1


def cmd_create(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.access import default_owner  # noqa: PLC0415
    from mythlab.compiler.service import create_experiment, experiment_to_dict  # noqa: PLC0415
    from mythlab.database import session_scope  # noqa: PLC0415

    try:
        with session_scope(_factory(settings)) as session:
            record = create_experiment(
                session,
                owner_id=default_owner(settings.is_public),
                template_id=args.template,
                template_version=args.template_version,
                parameters=_parameters(args.param),
                title=args.title,
                question=args.question,
                datasets=args.dataset,
                engine_profile_id=args.profile,
                n_units=args.units,
                seed=args.seed,
                max_units_per_group=args.max_per_group,
                origins=args.origin or None,
            )
            body = experiment_to_dict(record)
    except _errors() as exc:
        return _fail(exc)
    print(f"Created draft {body['id']}.")
    _print_json(body["spec"])
    return 0


def cmd_list(_args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.compiler.service import list_experiments  # noqa: PLC0415

    with _factory(settings)() as session:
        rows = list_experiments(session, None)
        if not rows:
            print("No experiments yet. Create one with 'mythlab experiment create'.")
        for r in rows:
            units = f"{r.unit_count:>6,} units" if r.status == "locked" else " " * 12
            print(f"  {r.id:<14} {r.status:<6} {units}  {r.template_id}  {r.title}")
    return 0


def cmd_show(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.compiler.service import experiment_to_dict  # noqa: PLC0415

    try:
        with _factory(settings)() as session:
            _print_json(experiment_to_dict(_record(session, args.experiment_id)))
    except _errors() as exc:
        return _fail(exc)
    return 0


def cmd_edit(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.compiler.service import update_draft  # noqa: PLC0415
    from mythlab.database import session_scope  # noqa: PLC0415

    try:
        data = json.loads(Path(args.spec_file).read_text(encoding="utf-8"))
        with session_scope(_factory(settings)) as session:
            update_draft(session, _record(session, args.experiment_id), data)
    except (OSError, json.JSONDecodeError) as exc:
        return _fail(f"cannot read {args.spec_file}: {exc}")
    except _errors() as exc:
        return _fail(exc)
    print(f"Updated draft {args.experiment_id}.")
    return 0


def cmd_count(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.compiler.service import count_experiment  # noqa: PLC0415

    try:
        with _factory(settings)() as session:
            _print_json(
                count_experiment(session, settings, _record(session, args.experiment_id), None)
            )
    except _errors() as exc:
        return _fail(exc)
    return 0


def cmd_preview(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.compiler.service import preview_experiment  # noqa: PLC0415

    try:
        with _factory(settings)() as session:
            record = _record(session, args.experiment_id)
            _print_json(preview_experiment(session, settings, record, None, args.n))
    except _errors() as exc:
        return _fail(exc)
    return 0


def cmd_lock(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.compiler.service import lock_experiment  # noqa: PLC0415
    from mythlab.database import session_scope  # noqa: PLC0415

    if args.yes != args.experiment_id:
        print(
            "Locking is permanent: the spec and its positions can never be changed again.\n"
            f"Re-run with --yes {args.experiment_id} to confirm."
        )
        return 1
    try:
        with session_scope(_factory(settings)) as session:
            record = lock_experiment(
                session,
                settings,
                _record(session, args.experiment_id),
                None,
                None,
                on_step=_progress("Drawing"),
            )
            print(file=sys.stderr)
            sha, units = record.spec_sha256, record.unit_count
    except KeyboardInterrupt:
        print("\nStopped. Nothing was written; the draft is unchanged.", file=sys.stderr)
        return 130
    except _errors() as exc:
        print(file=sys.stderr)
        return _fail(exc)
    print(f"Locked {args.experiment_id}: {units:,} units, spec sha256 {sha}.")
    return 0


def cmd_new_version(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.compiler.service import new_version  # noqa: PLC0415
    from mythlab.database import session_scope  # noqa: PLC0415

    try:
        with session_scope(_factory(settings)) as session:
            draft = new_version(session, _record(session, args.experiment_id))
            draft_id = draft.id
    except _errors() as exc:
        return _fail(exc)
    print(f"Created draft {draft_id} from {args.experiment_id}.")
    return 0


def cmd_history(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from sqlalchemy import select  # noqa: PLC0415

    from mythlab.database.models import ExperimentRecord  # noqa: PLC0415

    try:
        with _factory(settings)() as session:
            record = _record(session, args.experiment_id)
            versions = session.scalars(
                select(ExperimentRecord)
                .where(ExperimentRecord.hypothesis_id == record.hypothesis_id)
                .order_by(ExperimentRecord.version)
            )
            for v in versions:
                parent = f"  from {v.parent_version_id}" if v.parent_version_id else ""
                sha = (v.spec_sha256 or "")[:16]
                print(f"  {v.id:<14} {v.status:<6} {sha:<16}{parent}")
    except _errors() as exc:
        return _fail(exc)
    return 0


def cmd_export(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.compiler.service import experiment_to_dict  # noqa: PLC0415
    from mythlab.database.models import ExperimentPositionRecord  # noqa: PLC0415
    from mythlab.provenance import COPYRIGHT  # noqa: PLC0415
    from mythlab.storage import write_text_atomic  # noqa: PLC0415

    try:
        with _factory(settings)() as session:
            record = _record(session, args.experiment_id)
            body = experiment_to_dict(record)
            positions = [
                {
                    "pair_id": p.pair_id,
                    "arm": p.arm,
                    "position_id": p.position_id,
                    "fen": p.fen,
                    "group_id": p.group_id,
                    "origin": p.origin,
                    "features": json.loads(p.features_json),
                }
                for p in session.query(ExperimentPositionRecord)
                .filter(ExperimentPositionRecord.experiment_id == record.id)
                .order_by(ExperimentPositionRecord.id)
            ]
    except _errors() as exc:
        return _fail(exc)
    body["positions"] = positions
    body["copyright"] = COPYRIGHT
    write_text_atomic(Path(args.output), json.dumps(body, indent=2, sort_keys=True) + "\n")
    print(f"Wrote {args.experiment_id} ({len(positions):,} stored positions) to {args.output}")
    return 0


def cmd_verify(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.compiler.service import verify_experiment  # noqa: PLC0415

    try:
        with _factory(settings)() as session:
            report = verify_experiment(
                session,
                settings,
                _record(session, args.experiment_id),
                None,
                on_step=_progress("Redrawing"),
            )
            print(file=sys.stderr)
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 130
    except _errors() as exc:
        return _fail(exc)
    _print_json(report)
    if report["verified"]:
        print(f"{args.experiment_id} verified: the spec hash and every stored position match.")
        return 0
    print(f"{args.experiment_id} did NOT verify.", file=sys.stderr)
    return 1


def cmd_remove(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.compiler.service import remove_draft  # noqa: PLC0415
    from mythlab.database import session_scope  # noqa: PLC0415

    if args.yes != args.experiment_id:
        print(f"Re-run with --yes {args.experiment_id} to remove this draft.")
        return 1
    try:
        with session_scope(_factory(settings)) as session:
            remove_draft(session, _record(session, args.experiment_id))
    except _errors() as exc:
        return _fail(exc)
    print(f"Removed draft {args.experiment_id}.")
    return 0


# ------------------------------------------------------------------ parser


def cmd_run(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.jobs import run_job_now  # noqa: PLC0415
    from mythlab.simulation.runs import Purpose, start_run  # noqa: PLC0415

    if settings.is_public:
        return _fail("Experiment runs happen only in the local research lab.")
    purpose: Purpose = "sensitivity_budget" if args.sensitivity_profile else "primary"
    try:
        with session_scope(_factory(settings)) as session:
            run, job = start_run(
                session,
                _record(session, args.experiment_id),
                purpose=purpose,
                profile_id=args.sensitivity_profile,
            )
            run_id, job_id, expected = run.id, job.id, run.expected_trials
    except _errors() as exc:  # RunError is a ValueError
        return _fail(exc)
    print(f"Run {run_id} ({purpose}, {expected:,} evaluations) queued as job {job_id}.")
    if not args.now:
        print("Start 'mythlab worker' (or 'mythlab serve --worker') to run it.")
        return 0
    status = run_job_now(settings, job_id, handle_signals=True)
    print(f"Job {job_id}: {status}")
    return 0 if status == "completed" else 1


def cmd_runs(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.simulation.runs import run_to_dict, runs_for  # noqa: PLC0415

    with session_scope(_factory(settings)) as session:
        record = _record(session, args.experiment_id)
        _print_json([run_to_dict(session, run) for run in runs_for(session, record.id)])
    return 0


def cmd_analyse(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.evidence.service import enqueue_analysis  # noqa: PLC0415
    from mythlab.jobs import run_job_now  # noqa: PLC0415

    if settings.is_public:
        return _fail("Analyses run only in the local research lab.")
    try:
        with session_scope(_factory(settings)) as session:
            job_id = enqueue_analysis(session, _record(session, args.experiment_id))
    except _errors() as exc:  # AnalysisError is a ValueError
        return _fail(exc)
    print(f"Analysis of {args.experiment_id} queued as job {job_id}.")
    if not args.now:
        print("Start 'mythlab worker' (or 'mythlab serve --worker') to run it.")
        return 0
    status = run_job_now(settings, job_id, handle_signals=True)
    print(f"Job {job_id}: {status}")
    if status != "completed":
        return 1
    return cmd_report(argparse.Namespace(experiment_id=args.experiment_id, json=False), settings)


def cmd_report(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.evidence.service import analysis_to_dict, latest_analysis  # noqa: PLC0415

    with session_scope(_factory(settings)) as session:
        record = _record(session, args.experiment_id)
        latest = latest_analysis(session, record.id)
        if latest is None:
            return _fail(f"{record.id} has not been analysed yet.")
        data = analysis_to_dict(latest)
    if args.json:
        _print_json(data)
        return 0
    r = data["results"]
    primary = r["contrasts"][0]
    low, high = primary["confidence_interval"]
    print(
        f"{record.id}: {r['label']}"
        + (" (requires further investigation)" if r["further_investigation"]["flag"] else "")
    )
    print(f"  {primary['label']}")
    print(
        f"  mean {primary['descriptive']['mean']:+.4f} expected score over {r['n_units']} units; "
        f"{r['interval_level']:.0%} interval [{low:+.4f}, {high:+.4f}], "
        f"ROPE [{r['rope'][0]:+.3f}, {r['rope'][1]:+.3f}]"
    )
    for reason in (
        primary["decision"]["reasons"] + r["further_investigation"]["reasons"] + r["notes"]
    ):
        print(f"  - {reason}")
    print(f"  analysis {data['id']}, run {data['run_id']}")
    return 0


def cmd_reproduce(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.evidence.service import (  # noqa: PLC0415
        latest_analysis,
        reproduce_analysis,
        resample_trials,
    )

    if not 0 <= args.sample <= 500:
        return _fail("--sample must be between 0 and 500.")
    try:
        with session_scope(_factory(settings)) as session:
            record = _record(session, args.experiment_id)
            latest = latest_analysis(session, record.id)
            if latest is None:
                return _fail(f"{record.id} has not been analysed yet.")
            check = reproduce_analysis(session, latest.id)
            resampled = (
                resample_trials(session, settings, latest.run_id, args.sample, args.seed)
                if args.sample
                else None
            )
    except _errors() as exc:
        return _fail(exc)
    if check["identical"]:
        print(f"Analysis {check['analysis_id']}: reproduced exactly from the stored trials.")
    else:
        print(f"Analysis {check['analysis_id']}: {len(check['differences'])} value(s) differ:")
        for path in check["differences"]:
            print(f"  - {path}")
    ok = bool(check["identical"])
    if resampled is not None:
        mismatches = resampled["mismatches"]
        print(
            f"Searched {resampled['sampled']} stored positions again: "
            + (
                "every score and best move matched."
                if not mismatches
                else f"{len(mismatches)} differ."
            )
        )
        for item in mismatches[:20]:
            print(f"  - {item['item_key']}: stored {item['stored']}, again {item['again']}")
        ok = ok and not mismatches
    return 0 if ok else 1


def _add_run_commands(exp: Any) -> None:
    """Simulation Arena and Evidence Engine commands (local research lab only)."""
    p = exp.add_parser(
        "run",
        help="evaluate a locked experiment with its engine profile (resumes an unfinished run)",
    )
    p.add_argument("experiment_id")
    p.add_argument(
        "--sensitivity-profile",
        default=None,
        metavar="PROFILE_ID",
        help="run the budget sensitivity analysis with this profile (4x the node limit)",
    )
    p.add_argument("--now", action="store_true", help="run in this process")
    p.set_defaults(func=cmd_run)
    p = exp.add_parser("analyse", help="analyse an experiment's complete run (Evidence Engine)")
    p.add_argument("experiment_id")
    p.add_argument("--now", action="store_true", help="run in this process")
    p.set_defaults(func=cmd_analyse)
    p = exp.add_parser("report", help="the latest analysis of an experiment")
    p.add_argument("experiment_id")
    p.add_argument("--json", action="store_true", help="the full stored analysis as JSON")
    p.set_defaults(func=cmd_report)
    p = exp.add_parser(
        "reproduce",
        help="repeat the latest analysis from the stored trials and compare every value",
    )
    p.add_argument("experiment_id")
    p.add_argument(
        "--sample",
        type=int,
        default=0,
        help="also search this many stored positions again with the engine (at most 500)",
    )
    p.add_argument("--seed", type=int, default=0, help="seed for choosing the sample")
    p.set_defaults(func=cmd_reproduce)
    p = exp.add_parser("runs", help="the runs of an experiment")
    p.add_argument("experiment_id")
    p.set_defaults(func=cmd_runs)


def add_experiment_commands(sub: Any) -> None:
    exp = sub.add_parser(
        "experiment", help="experiment builder and Myth Compiler (Phase 4)"
    ).add_subparsers(dest="experiment_command", required=True)

    exp.add_parser("templates", help="available templates").set_defaults(func=cmd_templates)
    p = exp.add_parser("parse", help="map a question to a template using the vocabulary")
    p.add_argument("text")
    p.set_defaults(func=cmd_parse)

    p = exp.add_parser("create", help="create a draft experiment from a template")
    p.add_argument("--template", required=True)
    p.add_argument("--template-version", type=int, default=None)
    p.add_argument("--question", required=True)
    p.add_argument("--title", default=None)
    p.add_argument("--dataset", action="append", required=True, help="repeat for several")
    p.add_argument(
        "--origin",
        action="append",
        choices=["game_derived", "imported_fen"],
        help="position origins to include (default: game_derived)",
    )
    p.add_argument("--profile", required=True, help="engine profile ID")
    p.add_argument("--units", type=int, required=True)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--max-per-group", type=int, default=2)
    p.add_argument("--param", action="append", default=[], metavar="NAME=VALUE")
    p.set_defaults(func=cmd_create)

    exp.add_parser("list", help="all experiments").set_defaults(func=cmd_list)
    for name, func, text in (
        ("show", cmd_show, "one experiment with its spec, as JSON"),
        ("count", cmd_count, "population counts for a draft or locked experiment"),
        ("new-version", cmd_new_version, "start a new draft from a locked experiment"),
        ("history", cmd_history, "every version of the experiment's hypothesis"),
        ("verify", cmd_verify, "redraw a locked experiment and compare hash and positions"),
    ):
        p = exp.add_parser(name, help=text)
        p.add_argument("experiment_id")
        p.set_defaults(func=func)

    p = exp.add_parser("edit", help="replace a draft's spec with a JSON file")
    p.add_argument("experiment_id")
    p.add_argument("--spec-file", required=True)
    p.set_defaults(func=cmd_edit)
    p = exp.add_parser("preview", help="the first units in draw order, with their arms")
    p.add_argument("experiment_id")
    p.add_argument("-n", type=int, default=6)
    p.set_defaults(func=cmd_preview)
    p = exp.add_parser("lock", help="draw every unit and lock the experiment permanently")
    p.add_argument("experiment_id")
    p.add_argument("--yes", default="", metavar="EXPERIMENT_ID", help="type the ID to confirm")
    p.set_defaults(func=cmd_lock)
    _add_run_commands(exp)
    p = exp.add_parser("export", help="write the experiment and its stored positions as JSON")
    p.add_argument("experiment_id")
    p.add_argument("--output", required=True)
    p.set_defaults(func=cmd_export)
    p = exp.add_parser("remove", help="remove a draft (locked experiments stay)")
    p.add_argument("experiment_id")
    p.add_argument("--yes", default="", metavar="EXPERIMENT_ID", help="type the ID to confirm")
    p.set_defaults(func=cmd_remove)
