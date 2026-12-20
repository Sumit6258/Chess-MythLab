# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Command-line interface: ``mythlab <command>``.

Everything the UI can do should also be scriptable, which keeps features
testable without a browser. Built on the standard library's ``argparse`` to
avoid another dependency.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

import mythlab
from mythlab.config import Settings, get_settings
from mythlab.provenance import COPYRIGHT, PROJECT_NAME

if TYPE_CHECKING:
    from sqlalchemy.orm import Session, sessionmaker

ExitCode = int


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, indent=2, default=str))


# ------------------------------------------------------------------ commands


def cmd_version(_args: argparse.Namespace, _settings: Settings) -> ExitCode:
    print(f"{PROJECT_NAME} {mythlab.__version__}\n{COPYRIGHT}")
    return 0


def cmd_diagnose(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.diagnostics import Level, build_report, render_text  # noqa: PLC0415

    report = build_report(settings, include_sizes=not args.no_sizes)
    if args.json:
        _print_json(report.to_dict())
    else:
        print(render_text(report))
    return 1 if any(f.level is Level.ERROR for f in report.findings) else 0


def cmd_storage_status(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.storage import inspect_data_dir  # noqa: PLC0415

    status = inspect_data_dir(settings)
    if args.json:
        _print_json(status.to_dict())
    else:
        print(f"{status.state.value}: {status.message}")
    return 0 if status.ready else 1


def cmd_storage_init(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import (  # noqa: PLC0415
        make_engine,
        make_session_factory,
        record_data_dir,
        session_scope,
        upgrade_database,
    )
    from mythlab.storage import DataDirError, init_data_dir  # noqa: PLC0415

    try:
        marker = init_data_dir(settings, allow_same_device=args.allow_same_device)
    except DataDirError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    assert settings.data_dir is not None
    upgrade_database(settings)
    factory = make_session_factory(make_engine(settings))
    with session_scope(factory) as session:
        record_data_dir(session, marker, settings.data_dir)
    print(f"Data directory ready: {settings.data_dir}\n  id: {marker.datadir_id}")
    return 0


def cmd_storage_doctor(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.storage import run_doctor  # noqa: PLC0415

    report = run_doctor(settings)
    if args.json:
        _print_json(report.to_dict())
        return 0 if report.healthy else 1
    print(f"Data directory: {report.status.state.value}: {report.status.message}")
    if report.orphans:
        print(f"Orphaned partial files ({len(report.orphans)}), left in place for inspection:")
        for orphan in report.orphans:
            print(f"  {orphan.relpath}  {orphan.size_bytes} bytes  {orphan.modified_at}")
    else:
        print("No orphaned partial files.")
    if report.appledouble_files:
        print(
            f"Note: {report.appledouble_files} macOS '._' metadata files found "
            "(normal on exFAT drives; ignored by MythLab)."
        )
    return 0 if report.healthy else 1


def cmd_db_upgrade(_args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import upgrade_database  # noqa: PLC0415

    upgrade_database(settings)
    print(f"Database at {settings.db_path} is up to date.")
    return 0


def cmd_position_inspect(args: argparse.Namespace, _settings: Settings) -> ExitCode:
    from mythlab.chess import (  # noqa: PLC0415
        FenError,
        extract_features,
        parse_fen,
        position_id,
        position_key,
    )

    try:
        board = parse_fen(args.fen)
    except FenError as exc:
        print(f"error: {exc}", file=sys.stderr)
        for problem in exc.problems:
            print(f"  - [{problem.code}] {problem.message}", file=sys.stderr)
        return 1
    _print_json(
        {
            "position_id": position_id(board),
            "position_key": position_key(board),
            "features": extract_features(board).to_dict(),
        }
    )
    return 0


# ------------------------------------------------------------------ Position Foundry and jobs


def _session_factory(settings: Settings) -> sessionmaker[Session]:
    from mythlab.database import make_engine, make_session_factory, upgrade_database  # noqa: PLC0415

    upgrade_database(settings)
    return make_session_factory(make_engine(settings))


def cmd_worker(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.jobs import WorkerAlreadyRunningError, run_worker  # noqa: PLC0415

    if not args.once:
        print("Chess MythLab worker running. Press Ctrl+C to stop after the current unit of work.")
    try:
        processed = run_worker(
            settings, once=args.once, handle_signals=True, parent_pid=args.parent_pid
        )
    except WorkerAlreadyRunningError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(
            "Worker stopped immediately. Running jobs are marked interrupted when a worker next starts."
        )
        return 130
    print(f"Worker stopped. Jobs processed: {processed}.")
    return 0


def cmd_worker_health(_args: argparse.Namespace, settings: Settings) -> ExitCode:
    """Exit 0 when the worker's database heartbeat is fresh (container health check)."""
    from mythlab.jobs import worker_status  # noqa: PLC0415

    status = worker_status(settings)
    if status["alive"]:
        print(f"Worker alive (pid {status['pid']}, job {status['current_job'] or 'none'}).")
        return 0
    print(
        f"Worker not alive (last heartbeat {status.get('heartbeat_at') or 'never'}).",
        file=sys.stderr,
    )
    return 1


def _build_params(args: argparse.Namespace) -> Any:
    from mythlab.position_foundry.params import (  # noqa: PLC0415
        FenListParams,
        FilterSpec,
        PgnParams,
        RandomParams,
        TransformParams,
    )

    match args.foundry_command:
        case "pgn":
            return PgnParams(
                path=args.path,
                max_games=args.max_games,
                skip_opening_plies=args.skip_opening_plies,
                max_per_game=args.per_game,
                min_gap_plies=args.min_gap,
                seed=args.seed,
            )
        case "random":
            return RandomParams(
                games=args.games,
                min_plies=args.min_plies,
                max_plies=args.max_plies,
                max_per_game=args.per_game,
                seed=args.seed,
            )
        case "fen":
            from pathlib import Path  # noqa: PLC0415

            return FenListParams(text=Path(args.file).read_text(encoding="utf-8"))
        case _:
            filters = FilterSpec(quiet_only=args.quiet_only, quality_min=args.quality_min)
            return TransformParams(
                source_dataset_id=args.source, transform=args.transform, filters=filters
            )


def _provenance(args: argparse.Namespace, settings: Settings) -> Any:
    """Source record for the dataset; required for curated datasets on a public server."""
    from mythlab.position_foundry.service import DatasetError, DatasetProvenance  # noqa: PLC0415

    given = {
        "source_name": args.source_name,
        "source_url": args.source_url,
        "licence": args.licence,
        "source_date": args.source_date,
        "retrieved_at": args.retrieved_at,
        "processing": args.processing,
        "notes": args.notes,
    }
    if not any(given.values()):
        if settings.is_public and args.foundry_command in {"pgn", "fen"}:
            raise DatasetError(
                "Curated public datasets need their source recorded: give at least "
                "--source-name and --licence (see docs/setup/DEPLOYMENT.md)."
            )
        return None
    return DatasetProvenance(**{k: v for k, v in given.items() if v is not None})


def cmd_foundry(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from pydantic import ValidationError  # noqa: PLC0415

    from mythlab.access import default_owner  # noqa: PLC0415
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.jobs import run_job_now  # noqa: PLC0415
    from mythlab.position_foundry.service import DatasetError, create_dataset  # noqa: PLC0415
    from mythlab.storage import DataDirError, InsufficientSpaceError  # noqa: PLC0415

    try:
        params = _build_params(args)
        provenance = _provenance(args, settings)
        with session_scope(_session_factory(settings)) as session:
            dataset, job_id = create_dataset(
                session,
                settings,
                args.name,
                params,
                owner_id=default_owner(settings.is_public),
                provenance=provenance,
            )
            dataset_id = dataset.id
    except (ValidationError, DatasetError, DataDirError, InsufficientSpaceError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Created dataset {dataset_id}; job {job_id} queued.")
    if not args.now:
        print("Start 'mythlab worker' (or 'mythlab serve --worker') to generate it.")
        return 0
    status = run_job_now(settings, job_id, handle_signals=True)
    print(f"Job {job_id}: {status}")
    return (
        cmd_datasets_show(argparse.Namespace(dataset_id=dataset_id, stats=False), settings)
        if status == "completed"
        else 1
    )


def cmd_chesscom_archives(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.sources.chesscom import ChessComClient, ChessComError  # noqa: PLC0415
    from mythlab.storage import DataDirError, require_ready  # noqa: PLC0415

    if settings.is_public:
        print("error: Chess.com imports run only in the local research lab.", file=sys.stderr)
        return 1
    try:
        status = require_ready(settings)
        assert status.path is not None
        client = ChessComClient(
            cache_dir=status.path / "cache" / "chesscom", contact=settings.chesscom_contact
        )
        months = client.archives(args.username)
    except (ChessComError, DataDirError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if not months:
        print(f"{args.username} has no game archives.")
    for month in reversed(months):
        print(month)
    return 0


def cmd_chesscom_import(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from pydantic import ValidationError  # noqa: PLC0415

    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.jobs import run_job_now  # noqa: PLC0415
    from mythlab.jobs.queue import enqueue  # noqa: PLC0415
    from mythlab.sources.jobs import JOB_TYPE, ChessComImportParams  # noqa: PLC0415
    from mythlab.storage import DataDirError, require_ready  # noqa: PLC0415

    if settings.is_public:
        print("error: Chess.com imports run only in the local research lab.", file=sys.stderr)
        return 1
    body: dict[str, Any] = {
        "username": args.username,
        "first_month": args.first,
        "last_month": args.last or args.first,
        "time_classes": args.time_class or None,
        "rated_only": args.rated_only,
        "max_games": args.max_games,
    }
    if args.dataset:
        body["dataset"] = {"name": args.dataset, "max_per_game": args.per_game, "seed": args.seed}
    try:
        require_ready(settings)
        params = ChessComImportParams.model_validate(body)
        with session_scope(_session_factory(settings)) as session:
            job_id = enqueue(session, JOB_TYPE, params.model_dump(mode="json")).id
    except (ValidationError, DataDirError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if not settings.chesscom_contact:
        print(
            "note: CHESSMYTHLAB_CHESSCOM_CONTACT is not set. Chess.com asks API clients to "
            "send contact details; set an email address or URL in .env."
        )
    print(f"Chess.com import of {params.username} queued as job {job_id}.")
    if not args.now:
        print("Start 'mythlab worker' (or 'mythlab serve --worker') to run it.")
        return 0
    status = run_job_now(settings, job_id, handle_signals=True)
    print(f"Job {job_id}: {status}")
    cmd_jobs_show(argparse.Namespace(job_id=job_id), settings)
    return 0 if status == "completed" else 1


def cmd_jobs_list(_args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.jobs import job_to_dict, list_jobs, worker_status  # noqa: PLC0415

    worker = worker_status(settings)
    print(f"Worker: {'running, pid ' + str(worker['pid']) if worker['alive'] else 'not running'}")
    with _session_factory(settings)() as session:
        jobs = [job_to_dict(j) for j in list_jobs(session, limit=20)]
    if not jobs:
        print("No jobs yet.")
    for job in jobs:
        percent = (
            f"{job['progress_percent']:5.1f}%" if job["progress_percent"] is not None else "     -"
        )
        print(f"  {job['id']}  {job['status']:<11} {percent}  {job['progress_note'] or ''}")
        if job["status_reason"] and job["status"] != "completed":
            print(f"      {job['status_reason'].splitlines()[0]}")
    return 0


def cmd_jobs_show(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.jobs import get_job, job_to_dict  # noqa: PLC0415

    with _session_factory(settings)() as session:
        job = get_job(session, args.job_id)
        if job is None:
            print(f"error: job {args.job_id} does not exist", file=sys.stderr)
            return 1
        _print_json(job_to_dict(job))
    return 0


def cmd_jobs_change(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.jobs import JobStateError, request_cancel, request_resume  # noqa: PLC0415

    action = request_cancel if args.jobs_command == "cancel" else request_resume
    try:
        with session_scope(_session_factory(settings)) as session:
            job = action(session, args.job_id)
            pending = " (stops at the next unit of work)" if job.cancel_requested else ""
            print(f"{job.id}: {job.status}{pending}")
    except JobStateError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_datasets_list(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.position_foundry.service import availability, list_datasets  # noqa: PLC0415

    with _session_factory(settings)() as session:
        rows = list_datasets(session, include_removed=args.all)
        if not rows:
            print("No datasets yet. Create one with 'mythlab foundry pgn|random|fen|transform'.")
        for d in rows:
            avail = availability(settings, d)
            flag = "" if avail.available else "  [unavailable]"
            print(f"  {d.id}  {d.kind:<9} {d.status:<11} {d.row_count:>10,} rows  {d.name}{flag}")
    return 0


def cmd_datasets_show(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database.models import DatasetRecord  # noqa: PLC0415
    from mythlab.position_foundry.reader import dataset_stats  # noqa: PLC0415
    from mythlab.position_foundry.service import availability, dataset_to_dict  # noqa: PLC0415

    with _session_factory(settings)() as session:
        dataset = session.get(DatasetRecord, args.dataset_id)
        if dataset is None:
            print(f"error: dataset {args.dataset_id} does not exist", file=sys.stderr)
            return 1
        avail = availability(settings, dataset)
        body = dataset_to_dict(dataset, avail)
        if args.stats and avail.available and avail.path is not None:
            body["stats"] = dataset_stats(avail.path)
        _print_json(body)
    return 0


def cmd_datasets_export(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from pathlib import Path  # noqa: PLC0415

    from mythlab.database.models import DatasetRecord  # noqa: PLC0415
    from mythlab.position_foundry.reader import PositionFilter, export_lines  # noqa: PLC0415
    from mythlab.position_foundry.service import DatasetError, dataset_dir_or_raise  # noqa: PLC0415
    from mythlab.storage import write_text_atomic  # noqa: PLC0415

    with _session_factory(settings)() as session:
        dataset = session.get(DatasetRecord, args.dataset_id)
        if dataset is None:
            print(f"error: dataset {args.dataset_id} does not exist", file=sys.stderr)
            return 1
        try:
            folder = dataset_dir_or_raise(settings, dataset)
        except DatasetError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    flt = PositionFilter(quiet_only=args.quiet_only, quality_min=args.quality_min)
    text = "".join(export_lines(folder, flt, args.format, args.limit))
    write_text_atomic(Path(args.output), text)
    print(
        f"Wrote {text.count(chr(10)) - (1 if args.format == 'csv' else 0):,} positions to {args.output}"
    )
    return 0


def cmd_datasets_remove(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import session_scope  # noqa: PLC0415
    from mythlab.position_foundry.service import DatasetError, remove_dataset  # noqa: PLC0415

    if not args.yes:
        print(
            "Removing moves the dataset folder to 'trash/' on the data drive. Re-run with --yes to confirm."
        )
        return 1
    try:
        with session_scope(_session_factory(settings)) as session:
            target = remove_dataset(session, settings, args.dataset_id)
    except DatasetError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if settings.is_public:
        print(
            f"Moved to {target}. Public mode deletes it permanently after "
            f"{settings.deletion_grace_days} days."
        )
        return 0
    print(f"Moved to {target}. Delete it from the trash folder when it is no longer needed.")
    return 0


def cmd_serve(args: argparse.Namespace, settings: Settings) -> ExitCode:
    import signal  # noqa: PLC0415

    import uvicorn  # noqa: PLC0415

    def stop_on_sigterm(_signum: int, _frame: object) -> None:
        raise SystemExit(0)

    # uvicorn handles SIGTERM itself, then restores the previous handler and
    # raises the signal again. Python's default SIGTERM action ends the process
    # at once, which would skip the cleanup below and orphan the worker; this
    # handler turns the re-raised signal into a normal exit instead.
    signal.signal(signal.SIGTERM, stop_on_sigterm)

    command = [sys.executable, "-m", "mythlab.cli", "worker", "--parent-pid", str(os.getpid())]
    supervisor = _WorkerSupervisor(command, restart=settings.is_public) if args.worker else None
    if supervisor is not None:
        # A separate process: generation is CPU-bound and must never block the API.
        supervisor.start()
    # Public mode: one API process (the request rate limiter lives in memory),
    # no Server header, and no X-Forwarded-* trust; the client address comes
    # from CF-Connecting-IP when CHESSMYTHLAB_TRUST_CLOUDFLARE_IP_HEADER is set.
    extra: dict[str, Any] = (
        {"server_header": False, "proxy_headers": False, "workers": 1} if settings.is_public else {}
    )
    try:
        uvicorn.run("app.main:app", host=args.host, port=args.port, reload=args.reload, **extra)
    finally:
        if supervisor is not None:
            supervisor.stop()
    return 0


class _WorkerSupervisor:
    """Runs the worker beside the API and, on a public server, restarts it if it dies.

    Local mode starts the worker once, as before. A public server has nobody
    watching it, so an unexpected worker exit is restarted with a growing delay
    (up to one minute). Stopping is graceful: SIGTERM lets the worker checkpoint
    and mark its job interrupted, and it is killed only after 60 seconds.
    """

    def __init__(self, command: list[str], *, restart: bool) -> None:
        import threading  # noqa: PLC0415

        self._command = command
        self._restart = restart
        self._stopping = threading.Event()
        self._lock = threading.Lock()
        self._process: Any = None

    def _spawn(self) -> None:
        import subprocess  # noqa: PLC0415

        with self._lock:
            if not self._stopping.is_set():
                self._process = subprocess.Popen(self._command)  # noqa: S603 - own interpreter and module

    def start(self) -> None:
        import threading  # noqa: PLC0415

        self._spawn()
        if self._restart:
            threading.Thread(
                target=self._watch, name="mythlab-worker-supervisor", daemon=True
            ).start()

    def _watch(self) -> None:
        import time  # noqa: PLC0415

        delay = 1.0
        while not self._stopping.is_set():
            process = self._process
            started = time.monotonic()
            code = process.wait() if process is not None else None
            if self._stopping.is_set():
                return
            if time.monotonic() - started > 600:
                delay = 1.0  # it ran fine for a while: treat this as a fresh failure
            print(f"Worker exited with code {code}; restarting in {delay:.0f} s.", file=sys.stderr)
            if self._stopping.wait(delay):
                return
            delay = min(delay * 2, 60.0)
            self._spawn()

    def stop(self) -> None:
        import signal  # noqa: PLC0415
        import subprocess  # noqa: PLC0415

        with self._lock:
            self._stopping.set()
            process = self._process
        if process is not None and process.poll() is None:
            process.send_signal(signal.SIGTERM)  # graceful: checkpoint, mark interrupted, exit
            try:
                process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                process.kill()


# ------------------------------------------------------------------ parser


def build_parser() -> argparse.ArgumentParser:  # noqa: PLR0915 - declarative parser setup
    parser = argparse.ArgumentParser(prog="mythlab", description=f"{PROJECT_NAME} command line")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("version", help="show version and copyright").set_defaults(func=cmd_version)

    p = sub.add_parser("diagnose", help="report hardware, storage and tool availability")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--no-sizes", action="store_true", help="skip folder size measurement")
    p.set_defaults(func=cmd_diagnose)

    storage = sub.add_parser("storage", help="external data directory").add_subparsers(
        dest="storage_command", required=True
    )
    p = storage.add_parser("status", help="check the data directory")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_storage_status)
    p = storage.add_parser("init", help="initialise the data directory (one time)")
    p.add_argument(
        "--allow-same-device",
        action="store_true",
        help="allow a data directory on the same disk as the repository",
    )
    p.set_defaults(func=cmd_storage_init)
    p = storage.add_parser("doctor", help="read-only health check (never deletes)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_storage_doctor)

    db = sub.add_parser("db", help="metadata database").add_subparsers(
        dest="db_command", required=True
    )
    db.add_parser("upgrade", help="apply migrations").set_defaults(func=cmd_db_upgrade)

    position = sub.add_parser("position", help="position tools").add_subparsers(
        dest="position_command", required=True
    )
    p = position.add_parser("inspect", help="validate a FEN and print its features")
    p.add_argument("fen", help='FEN string, quoted, e.g. "8/8/8/8/8/8/8/K6k w - - 0 1"')
    p.set_defaults(func=cmd_position_inspect)

    p = sub.add_parser("worker", help="run the background job worker (one job at a time)")
    p.add_argument("--once", action="store_true", help="process the queued jobs, then exit")
    # Internal: set by 'serve --worker' so the worker stops if the server dies.
    p.add_argument("--parent-pid", type=int, default=None, help=argparse.SUPPRESS)
    p.set_defaults(func=cmd_worker)

    foundry = sub.add_parser("foundry", help="create position datasets").add_subparsers(
        dest="foundry_command", required=True
    )
    choices = {
        "pgn": "sample positions from a .pgn or .pgn.zst file",
        "random": "positions from random legal play (tests and baselines only)",
        "fen": "import a text file with one FEN per line",
        "transform": "derive a dataset from another one (for example colour-swapped copies)",
    }
    for name, help_text in choices.items():
        p = foundry.add_parser(name, help=help_text)
        p.add_argument("--name", required=True, help="dataset name")
        p.add_argument(
            "--now", action="store_true", help="run the job in this process instead of the worker"
        )
        source = p.add_argument_group("provenance (required for curated public datasets)")
        source.add_argument("--source-name", default=None, help="e.g. 'Lichess open database'")
        source.add_argument("--source-url", default=None)
        source.add_argument("--licence", default=None, help="SPDX identifier, e.g. CC0-1.0")
        source.add_argument("--source-date", default=None, help="period covered, e.g. 2026-11")
        source.add_argument("--retrieved-at", default=None, help="download date, e.g. 2026-12-14")
        source.add_argument("--processing", default=None, help="what was done to the source")
        source.add_argument("--notes", default=None)
        if name == "pgn":
            p.add_argument("path")
            p.add_argument("--max-games", type=int, default=None)
            p.add_argument("--skip-opening-plies", type=int, default=10)
            p.add_argument("--per-game", type=int, default=4)
            p.add_argument("--min-gap", type=int, default=4)
            p.add_argument("--seed", type=int, default=0)
        elif name == "random":
            p.add_argument("--games", type=int, default=1000)
            p.add_argument("--min-plies", type=int, default=10)
            p.add_argument("--max-plies", type=int, default=120)
            p.add_argument("--per-game", type=int, default=4)
            p.add_argument("--seed", type=int, default=0)
        elif name == "fen":
            p.add_argument("file")
        else:
            p.add_argument("source", help="ID of the source dataset")
            p.add_argument("--transform", choices=["colour_swap"], default="colour_swap")
            p.add_argument("--quiet-only", action="store_true")
            p.add_argument("--quality-min", type=float, default=None)
        p.set_defaults(func=cmd_foundry)

    chesscom = sub.add_parser(
        "chesscom", help="import games from the Chess.com Published-Data API (local lab only)"
    ).add_subparsers(dest="chesscom_command", required=True)
    p = chesscom.add_parser("archives", help="list the months in which a player has games")
    p.add_argument("username")
    p.set_defaults(func=cmd_chesscom_archives)
    p = chesscom.add_parser(
        "import",
        help="fetch a player's games over a range of months into an upload",
        description=(
            "Requests go one at a time. Only standard chess is kept, newest month first. "
            "Imported games are not cleared for redistribution and are never published."
        ),
    )
    p.add_argument("username")
    p.add_argument("--from", dest="first", required=True, help="first month, YYYY-MM")
    p.add_argument("--to", dest="last", default=None, help="last month, YYYY-MM (default: --from)")
    p.add_argument(
        "--time-class",
        action="append",
        choices=["bullet", "blitz", "rapid", "daily"],
        help="keep only this time class (repeat for several)",
    )
    p.add_argument("--rated-only", action="store_true")
    p.add_argument("--max-games", type=int, default=2000)
    p.add_argument("--dataset", default=None, help="also build a dataset with this name")
    p.add_argument("--per-game", type=int, default=4, help="positions per game for --dataset")
    p.add_argument("--seed", type=int, default=0, help="sampling seed for --dataset")
    p.add_argument("--now", action="store_true", help="run the import in this process")
    p.set_defaults(func=cmd_chesscom_import)

    jobs = sub.add_parser("jobs", help="background jobs").add_subparsers(
        dest="jobs_command", required=True
    )
    jobs.add_parser("list", help="recent jobs and worker state").set_defaults(func=cmd_jobs_list)
    p = jobs.add_parser("show", help="one job as JSON")
    p.add_argument("job_id")
    p.set_defaults(func=cmd_jobs_show)
    for name in ("cancel", "resume"):
        p = jobs.add_parser(name, help=f"{name} a job")
        p.add_argument("job_id")
        p.set_defaults(func=cmd_jobs_change)

    datasets = sub.add_parser("datasets", help="position datasets").add_subparsers(
        dest="datasets_command", required=True
    )
    p = datasets.add_parser("list", help="all datasets")
    p.add_argument("--all", action="store_true", help="include removed datasets")
    p.set_defaults(func=cmd_datasets_list)
    p = datasets.add_parser("show", help="dataset details as JSON")
    p.add_argument("dataset_id")
    p.add_argument("--stats", action="store_true", help="include diversity statistics")
    p.set_defaults(func=cmd_datasets_show)
    p = datasets.add_parser("export", help="write positions to a FEN or CSV file")
    p.add_argument("dataset_id")
    p.add_argument("output")
    p.add_argument("--format", choices=["fen", "csv"], default="fen")
    p.add_argument("--limit", type=int, default=100_000)
    p.add_argument("--quiet-only", action="store_true")
    p.add_argument("--quality-min", type=float, default=None)
    p.set_defaults(func=cmd_datasets_export)
    p = datasets.add_parser("remove", help="move a dataset to the trash folder on the data drive")
    p.add_argument("dataset_id")
    p.add_argument("--yes", action="store_true", help="confirm")
    p.set_defaults(func=cmd_datasets_remove)

    sub.add_parser(
        "worker-health", help="exit 0 if the background worker is alive (health checks)"
    ).set_defaults(func=cmd_worker_health)

    from mythlab.cli_admin import add_admin_commands  # noqa: PLC0415
    from mythlab.cli_engine import add_engine_commands  # noqa: PLC0415
    from mythlab.cli_experiment import add_experiment_commands  # noqa: PLC0415
    from mythlab.cli_publish import add_publish_command  # noqa: PLC0415
    from mythlab.cli_puzzles import add_puzzle_commands  # noqa: PLC0415

    add_engine_commands(sub)
    add_admin_commands(sub)
    add_experiment_commands(sub)
    add_publish_command(sub)
    add_puzzle_commands(sub)

    p = sub.add_parser("serve", help="run the API server")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--reload", action="store_true", help="auto-reload on code changes")
    p.add_argument("--worker", action="store_true", help="also run the background worker")
    p.set_defaults(func=cmd_serve)
    return parser


def main(argv: Sequence[str] | None = None, settings: Settings | None = None) -> ExitCode:
    args = build_parser().parse_args(argv)
    handler: Callable[[argparse.Namespace, Settings], ExitCode] = args.func
    return handler(args, settings or get_settings())


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
