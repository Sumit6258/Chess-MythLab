# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""FastAPI application factory.

``create_app(settings)`` builds a fresh app; tests pass their own settings so
they run against temporary folders. ``app`` is the instance uvicorn serves.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import mythlab
from app.api import board, datasets, jobs, system
from mythlab.chess import FenError, MoveError, PgnError
from mythlab.config import Settings, get_settings
from mythlab.database import make_engine, make_session_factory, upgrade_database
from mythlab.jobs import JobStateError
from mythlab.position_foundry.service import DatasetError
from mythlab.provenance import COPYRIGHT, OWNER, PROJECT_NAME
from mythlab.storage import DataDirError, InsufficientSpaceError


def create_app(settings: Settings | None = None, *, migrate: bool = True) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if migrate:
            upgrade_database(cfg)
        yield

    app = FastAPI(
        title=f"{PROJECT_NAME} API",
        version=mythlab.__version__,
        description=f"{PROJECT_NAME} local research API. {COPYRIGHT}",
        contact={"name": OWNER},
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.session_factory = make_session_factory(make_engine(cfg))

    @app.exception_handler(FenError)
    async def fen_error(_request: Request, exc: FenError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "detail": {
                    "type": "fen_error",
                    "message": str(exc),
                    "problems": [{"code": p.code, "message": p.message} for p in exc.problems],
                }
            },
        )

    @app.exception_handler(MoveError)
    async def move_error(_request: Request, exc: MoveError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "detail": {
                    "type": "move_error",
                    "message": str(exc),
                    "index": exc.index,
                    "move": exc.move,
                }
            },
        )

    @app.exception_handler(PgnError)
    async def pgn_error(_request: Request, exc: PgnError) -> JSONResponse:
        return JSONResponse(
            status_code=422, content={"detail": {"type": "pgn_error", "message": str(exc)}}
        )

    def _error(status_code: int, kind: str, message: str, **extra: object) -> JSONResponse:
        return JSONResponse(
            status_code=status_code, content={"detail": {"type": kind, "message": message, **extra}}
        )

    @app.exception_handler(DataDirError)
    async def data_dir_error(_request: Request, exc: DataDirError) -> JSONResponse:
        return _error(409, "data_dir_error", str(exc), state=exc.status.state.value)

    @app.exception_handler(InsufficientSpaceError)
    async def space_error(_request: Request, exc: InsufficientSpaceError) -> JSONResponse:
        return _error(409, "space_error", str(exc))

    @app.exception_handler(DatasetError)
    async def dataset_error(_request: Request, exc: DatasetError) -> JSONResponse:
        return _error(422, "dataset_error", str(exc))

    @app.exception_handler(JobStateError)
    async def job_state_error(_request: Request, exc: JobStateError) -> JSONResponse:
        return _error(409, "job_state_error", str(exc))

    app.include_router(system.router, prefix="/api")
    app.include_router(datasets.router, prefix="/api")
    app.include_router(jobs.router, prefix="/api")
    app.include_router(board.router, prefix="/api")

    @app.get("/api/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": mythlab.__version__}

    # In production the built frontend is served by this same process, which
    # saves the RAM of a separate web server. Mounted last so /api wins.
    if cfg.frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=cfg.frontend_dist, html=True), name="frontend")
    return app


app = create_app()
