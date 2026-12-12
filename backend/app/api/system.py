# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""System routes: diagnostics, storage status and project information.

Diagnostics and storage describe the machine (paths, hardware, tools). They
exist only in local mode; on the public server the administrator reads them
with ``mythlab diagnose`` and ``mythlab storage status``.
"""

from __future__ import annotations

import importlib.metadata
from typing import Any

from fastapi import APIRouter, Depends
from starlette.concurrency import run_in_threadpool

import mythlab
from app.deps import SessionDep, SettingsDep
from app.security import local_only
from mythlab.diagnostics import build_report
from mythlab.engines.registry import list_engines
from mythlab.provenance import COPYRIGHT, FOOTER, OWNER, PROJECT_NAME, TAGLINE
from mythlab.storage import inspect_data_dir

router = APIRouter(prefix="/system", tags=["system"])

# Licences of the main third-party components, shown on the About page.
_THIRD_PARTY = [
    ("chess", "python-chess", "GPL-3.0-or-later"),
    ("fastapi", "FastAPI", "MIT"),
    ("pydantic", "Pydantic", "MIT"),
    ("sqlalchemy", "SQLAlchemy", "MIT"),
    ("alembic", "Alembic", "MIT"),
    ("psutil", "psutil", "BSD-3-Clause"),
    ("polars", "Polars", "MIT"),
    ("zstandard", "zstandard", "BSD-3-Clause"),
]


@router.get("/diagnostics", dependencies=[Depends(local_only)])
async def diagnostics(settings: SettingsDep, sizes: bool = True) -> dict[str, Any]:
    # Folder-size measurement walks the file tree; run it off the event loop.
    report = await run_in_threadpool(build_report, settings, include_sizes=sizes)
    return report.to_dict()


@router.get("/storage", dependencies=[Depends(local_only)])
def storage(settings: SettingsDep) -> dict[str, Any]:
    return inspect_data_dir(settings).to_dict()


@router.get("/about")
def about(settings: SettingsDep, session: SessionDep) -> dict[str, Any]:
    components = []
    for dist, name, licence in _THIRD_PARTY:
        try:
            version: str | None = importlib.metadata.version(dist)
        except importlib.metadata.PackageNotFoundError:
            version = None
        components.append({"name": name, "version": version, "licence": licence})
    if settings.is_public:
        # The public server runs Stockfish as a separate program; name it here.
        for engine in list_engines(session):
            components.append(
                {
                    "name": engine.uci_id_name,
                    "version": None,
                    "licence": "GPL-3.0 (separate program)",
                }
            )
    return {
        "project": PROJECT_NAME,
        "tagline": TAGLINE,
        "version": mythlab.__version__,
        "owner": OWNER,
        "copyright": COPYRIGHT,
        "footer": FOOTER,
        "components": components,
    }
