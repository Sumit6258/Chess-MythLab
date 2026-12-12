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
import sys
from collections.abc import Callable, Sequence
from typing import Any

import mythlab
from mythlab.config import Settings, get_settings
from mythlab.provenance import COPYRIGHT, PROJECT_NAME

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


def cmd_serve(args: argparse.Namespace, _settings: Settings) -> ExitCode:
    import uvicorn  # noqa: PLC0415

    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=args.reload)
    return 0


# ------------------------------------------------------------------ parser


def build_parser() -> argparse.ArgumentParser:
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

    p = sub.add_parser("serve", help="run the API server")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--reload", action="store_true", help="auto-reload on code changes")
    p.set_defaults(func=cmd_serve)
    return parser


def main(argv: Sequence[str] | None = None, settings: Settings | None = None) -> ExitCode:
    args = build_parser().parse_args(argv)
    handler: Callable[[argparse.Namespace, Settings], ExitCode] = args.func
    return handler(args, settings or get_settings())


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
