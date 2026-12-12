# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""FastAPI dependencies.

Routes receive settings through ``Depends(settings_dep)``. Tests replace it
with ``app.dependency_overrides`` so they never touch the real ``.env`` or the
real external drive.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session, sessionmaker

from mythlab.config import Settings
from mythlab.database import session_scope


def settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(settings_dep)]


def session_dep(request: Request) -> Iterator[Session]:
    """One database session per request: committed on success, rolled back on error."""
    factory: sessionmaker[Session] = request.app.state.session_factory
    with session_scope(factory) as session:
        yield session


SessionDep = Annotated[Session, Depends(session_dep)]
