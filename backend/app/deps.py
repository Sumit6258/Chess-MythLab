# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""FastAPI dependencies.

Routes receive settings through ``Depends(settings_dep)``. Tests replace it
with ``app.dependency_overrides`` so they never touch the real ``.env`` or the
real external drive.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from mythlab.config import Settings


def settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(settings_dep)]
