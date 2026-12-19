# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""``mythlab publish``: write the public site's static research catalogue.

Runs in the local research lab. The files it writes are meant to be reviewed
and committed by the lab owner; nothing is uploaded or deployed from here.
See mythlab/publish.py for the rules and docs/setup/DEPLOYMENT.md for the
workflow.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from mythlab.config import Settings

ExitCode = int


def cmd_publish(args: argparse.Namespace, settings: Settings) -> ExitCode:
    from mythlab.database import make_engine, make_session_factory, upgrade_database  # noqa: PLC0415
    from mythlab.publish import (  # noqa: PLC0415
        CATALOGUE_FILE,
        REPORTS_DIR,
        PublishError,
        plan_publication,
        write_publication,
    )

    output = Path(args.output).expanduser().resolve()
    if output.exists() and not output.is_dir():
        print(f"error: {output} is not a folder", file=sys.stderr)
        return 1
    upgrade_database(settings)
    factory = make_session_factory(make_engine(settings))
    try:
        with factory() as session:
            plan = plan_publication(
                session,
                settings,
                output,
                args.dataset or [],
                args.experiment or [],
                allow_synthetic=args.allow_synthetic,
            )
    except PublishError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    datasets = plan.catalogue["datasets"]
    experiments = plan.catalogue["experiments"]
    print(f"Catalogue: {len(datasets)} dataset(s), {len(experiments)} experiment(s)")
    for d in datasets:
        print(
            f"  dataset     {d['id']}  {d['name']}  ({d['origin_type']}, {d['position_count']:,} positions)"
        )
    for e in experiments:
        print(f"  experiment  {e['id']}  {e['title']}  ({e['unit_count']:,} units, {e['status']})")
    for name in plan.removed_reports:
        print(f"  remove      {REPORTS_DIR}/{name} (no longer published)")
    if args.dry_run:
        print("Dry run: nothing written.")
        return 0
    write_publication(output, plan)
    print(f"Wrote {output / CATALOGUE_FILE}")
    print("Review the files before committing them; they become public when the site is deployed.")
    return 0


def add_publish_command(sub: Any) -> None:
    p = sub.add_parser(
        "publish",
        help="write the public site's research catalogue (static JSON) from local results",
        description=(
            "Write catalogue.json and one report per experiment for the public static site. "
            "The named IDs are the complete published set: anything not named is removed from it."
        ),
    )
    p.add_argument(
        "--output", required=True, help="the site's research folder, e.g. frontend/public/research"
    )
    p.add_argument(
        "--dataset", action="append", metavar="ID", help="dataset to publish (repeat for several)"
    )
    p.add_argument(
        "--experiment", action="append", metavar="ID", help="locked experiment to publish (repeat)"
    )
    p.add_argument(
        "--allow-synthetic",
        action="store_true",
        help="allow generated (synthetic) datasets to be published",
    )
    p.add_argument(
        "--dry-run", action="store_true", help="show what would be written and write nothing"
    )
    p.set_defaults(func=cmd_publish)
