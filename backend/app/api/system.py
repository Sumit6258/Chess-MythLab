# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""System routes: diagnostics, storage status and project information."""

from __future__ import annotations

import importlib.metadata
from typing import Any

from fastapi import APIRouter
from starlette.concurrency import run_in_threadpool

import mythlab
from app.deps import SettingsDep
from mythlab.diagnostics import build_report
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


@router.get("/diagnostics")
async def diagnostics(settings: SettingsDep, sizes: bool = True) -> dict[str, Any]:
    # Folder-size measurement walks the file tree; run it off the event loop.
    report = await run_in_threadpool(build_report, settings, include_sizes=sizes)
    return report.to_dict()


@router.get("/storage")
def storage(settings: SettingsDep) -> dict[str, Any]:
    return inspect_data_dir(settings).to_dict()


@router.get("/about")
def about() -> dict[str, Any]:
    components = []
    for dist, name, licence in _THIRD_PARTY:
        try:
            version: str | None = importlib.metadata.version(dist)
        except importlib.metadata.PackageNotFoundError:
            version = None
        components.append({"name": name, "version": version, "licence": licence})
    return {
        "project": PROJECT_NAME,
        "tagline": TAGLINE,
        "version": mythlab.__version__,
        "owner": OWNER,
        "copyright": COPYRIGHT,
        "footer": FOOTER,
        "components": components,
    }
