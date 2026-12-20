# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""FastAPI application factory.

``create_app(settings)`` builds a fresh app; tests pass their own settings so
they run against temporary folders. ``app`` is the instance uvicorn serves.

The same factory serves both deployment modes. Public mode adds CORS for the
configured origins, security headers, identity, CSRF and rate checks on every
route, hides administrative routes and the OpenAPI pages, and turns internal
error text into generic messages. Local mode is unchanged.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from starlette.middleware.cors import CORSMiddleware

import mythlab
from app.api import (
    account,
    board,
    datasets,
    engines,
    experiments,
    jobs,
    puzzles,
    runs,
    sources,
    system,
)
from app.redaction import mask_paths
from app.security import BodySizeLimit, SecurityHeaders, request_guard
from mythlab.access import AccessDeniedError
from mythlab.access.deletion import DeletionError, reapply_ledger
from mythlab.access.identity import SignInError, UrllibGitHubClient
from mythlab.access.quotas import QuotaExceededError, RequestRateLimiter
from mythlab.backup import latest_snapshot_age_hours
from mythlab.chess import FenError, MoveError, PgnError
from mythlab.compiler.service import ExperimentError
from mythlab.config import Settings, get_settings
from mythlab.database import (
    EngineProfileRecord,
    EngineRecord,
    ExperimentLockedError,
    ProfileImmutableError,
    PublishedProfileRecord,
    make_engine,
    make_session_factory,
    session_scope,
    upgrade_database,
)
from mythlab.engines.analysis import AnalysisError
from mythlab.engines.registry import (
    EngineBinaryChangedError,
    EngineNotFoundError,
    EngineRegistryError,
)
from mythlab.engines.slot import EngineBusyError
from mythlab.engines.uci import EngineCrashedError, EngineStartError
from mythlab.jobs import JobStateError, worker_status
from mythlab.position_foundry.service import DatasetError
from mythlab.position_foundry.uploads import UploadError
from mythlab.provenance import COPYRIGHT, OWNER, PROJECT_NAME
from mythlab.storage import DataDirError, InsufficientSpaceError, inspect_data_dir
from mythlab.storage.guard import GB, internal_free_bytes

log = logging.getLogger("mythlab.api")


def create_app(  # noqa: PLR0915 - one exception handler per error type
    settings: Settings | None = None, *, migrate: bool = True
) -> FastAPI:
    cfg = settings or get_settings()
    public = cfg.is_public

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if migrate:
            upgrade_database(cfg)
        if public:
            _reapply_deletions(app)
        yield

    app = FastAPI(
        title=f"{PROJECT_NAME} API",
        version=mythlab.__version__,
        description=f"{PROJECT_NAME} research API. {COPYRIGHT}",
        contact={"name": OWNER},
        lifespan=lifespan,
        # The schema describes every route, including administrative ones that
        # public mode hides; it is not published there.
        openapi_url=None if public else "/openapi.json",
        docs_url=None if public else "/docs",
        redoc_url=None if public else "/redoc",
    )
    app.state.settings = cfg
    app.state.session_factory = make_session_factory(make_engine(cfg))
    app.state.rate_limiter = RequestRateLimiter()
    app.state.github_client_factory = UrllibGitHubClient

    # Middleware: the last one added runs first. CORS must see every response,
    # including 413 and 429, or the browser hides them from the frontend.
    app.add_middleware(BodySizeLimit, settings=cfg)
    if public:
        app.add_middleware(SecurityHeaders)
        contract = cors_contract()
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cfg.origins,
            allow_credentials=bool(contract["credentials"]),
            allow_methods=list(contract["methods"]),
            allow_headers=list(contract["request_headers"]),
            expose_headers=list(contract["exposed_headers"]),
            max_age=int(contract["max_age_seconds"]),
        )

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
        # Error text can quote a file path (a missing dataset folder, a source
        # file); public responses never show server paths.
        shown = mask_paths(message) if public else message
        return JSONResponse(
            status_code=status_code, content={"detail": {"type": kind, "message": shown, **extra}}
        )

    def _server_side(
        kind: str, exc: Exception, public_message: str, status: int = 503
    ) -> JSONResponse:
        log.warning("%s: %s", kind, exc)
        return _error(status, kind, public_message)

    @app.exception_handler(DataDirError)
    async def data_dir_error(_request: Request, exc: DataDirError) -> JSONResponse:
        if public:
            return _server_side("storage_unavailable", exc, "Storage is temporarily unavailable.")
        return _error(409, "data_dir_error", str(exc), state=exc.status.state.value)

    @app.exception_handler(InsufficientSpaceError)
    async def space_error(_request: Request, exc: InsufficientSpaceError) -> JSONResponse:
        if public:
            return _server_side("storage_full", exc, "The server is out of storage space for now.")
        return _error(409, "space_error", str(exc))

    @app.exception_handler(QuotaExceededError)
    async def quota_error(_request: Request, exc: QuotaExceededError) -> JSONResponse:
        response = _error(429, "rate_limited", str(exc), retry_after=exc.retry_after)
        response.headers["Retry-After"] = str(exc.retry_after)
        return response

    @app.exception_handler(AccessDeniedError)
    async def access_denied(_request: Request, _exc: AccessDeniedError) -> JSONResponse:
        return _error(404, "not_found", "Not found.")

    @app.exception_handler(UploadError)
    async def upload_error(_request: Request, exc: UploadError) -> JSONResponse:
        return _error(422, "upload_error", str(exc))

    @app.exception_handler(DeletionError)
    async def deletion_error(_request: Request, exc: DeletionError) -> JSONResponse:
        return _server_side(
            "deletion_unavailable", exc, "Deletion could not be recorded; try again later."
        )

    @app.exception_handler(SignInError)
    async def sign_in_error(_request: Request, exc: SignInError) -> JSONResponse:
        return _error(400, "sign_in_error", str(exc))

    if public:

        @app.exception_handler(Exception)
        async def unexpected(_request: Request, exc: Exception) -> JSONResponse:
            log.exception("Unhandled error", exc_info=exc)
            return _error(500, "server_error", "Something went wrong on the server.")

    @app.exception_handler(DatasetError)
    async def dataset_error(_request: Request, exc: DatasetError) -> JSONResponse:
        return _error(422, "dataset_error", str(exc))

    @app.exception_handler(ExperimentError)
    async def experiment_error(_request: Request, exc: ExperimentError) -> JSONResponse:
        return _error(422, "experiment_error", str(exc))

    @app.exception_handler(ExperimentLockedError)
    async def experiment_locked(_request: Request, exc: ExperimentLockedError) -> JSONResponse:
        return _error(409, "experiment_locked", str(exc))

    @app.exception_handler(JobStateError)
    async def job_state_error(_request: Request, exc: JobStateError) -> JSONResponse:
        return _error(409, "job_state_error", str(exc))

    @app.exception_handler(EngineRegistryError)
    async def engine_registry_error(_request: Request, exc: EngineRegistryError) -> JSONResponse:
        status = 404 if isinstance(exc, EngineNotFoundError) else 422
        return _error(status, "engine_error", str(exc))

    @app.exception_handler(AnalysisError)
    async def analysis_error(_request: Request, exc: AnalysisError) -> JSONResponse:
        return _error(422, "analysis_error", str(exc))

    @app.exception_handler(EngineBinaryChangedError)
    async def binary_changed(_request: Request, exc: EngineBinaryChangedError) -> JSONResponse:
        return _error(409, "engine_binary_changed", str(exc))

    @app.exception_handler(EngineBusyError)
    async def engine_busy(_request: Request, exc: EngineBusyError) -> JSONResponse:
        if public:
            response = _error(429, "engine_busy", "The engine is busy. Try again in a few seconds.")
            response.headers["Retry-After"] = "5"
            return response
        return _error(409, "engine_busy", str(exc))

    @app.exception_handler(ProfileImmutableError)
    async def profile_immutable(_request: Request, exc: ProfileImmutableError) -> JSONResponse:
        return _error(409, "profile_immutable", str(exc))

    @app.exception_handler(EngineStartError)
    async def engine_start(_request: Request, exc: EngineStartError) -> JSONResponse:
        if public:
            return _server_side(
                "engine_failed", exc, "The engine could not start. Try again later.", 502
            )
        return _error(502, "engine_failed", str(exc))

    @app.exception_handler(EngineCrashedError)
    async def engine_crashed(_request: Request, exc: EngineCrashedError) -> JSONResponse:
        if public:
            return _server_side(
                "engine_failed", exc, "The engine stopped unexpectedly. Try again.", 502
            )
        return _error(502, "engine_failed", str(exc))

    guard = [Depends(request_guard)]
    for router in (
        system.router,
        engines.router,
        datasets.router,
        experiments.router,
        jobs.router,
        board.router,
        account.router,
        sources.router,
        runs.router,
        puzzles.router,
    ):
        app.include_router(router, prefix="/api", dependencies=guard)

    @app.get("/api/health", tags=["system"])
    def health() -> dict[str, str]:
        """Liveness: the process answers. Deliberately checks nothing else."""
        return {"status": "ok", "version": mythlab.__version__}

    @app.get("/api/ready", tags=["system"])
    def ready() -> JSONResponse:
        """Readiness: database, storage, worker and (public mode) a usable engine."""
        checks = _readiness(app)
        ok = all(checks.values())
        return JSONResponse({"ready": ok, "checks": checks}, status_code=200 if ok else 503)

    # In production the built frontend is served by this same process, which
    # saves the RAM of a separate web server. Mounted last so /api wins.
    if cfg.frontend_dist.is_dir() and not public:
        app.mount("/", StaticFiles(directory=cfg.frontend_dist, html=True), name="frontend")
    return app


def cors_contract() -> dict[str, Any]:
    """Methods and headers the frontend may use cross-origin (app/cors_contract.json)."""
    loaded: dict[str, Any] = json.loads((Path(__file__).parent / "cors_contract.json").read_text())
    return loaded


def _readiness(app: FastAPI) -> dict[str, bool]:
    cfg: Settings = app.state.settings
    checks: dict[str, bool] = {"database": False}
    try:
        with session_scope(app.state.session_factory) as session:
            session.execute(text("SELECT 1"))
            checks["database"] = True
            if cfg.is_public:
                binary = session.scalar(
                    select(EngineRecord.binary_path)
                    .join(EngineProfileRecord, EngineProfileRecord.engine_id == EngineRecord.id)
                    .join(
                        PublishedProfileRecord,
                        PublishedProfileRecord.profile_id == EngineProfileRecord.id,
                    )
                    .where(EngineRecord.status == "active")
                    .limit(1)
                )
                checks["engine"] = bool(binary) and os.access(str(binary), os.X_OK)
    except Exception:
        log.exception("Readiness check failed")
        if cfg.is_public:
            checks.setdefault("engine", False)
    checks["storage"] = inspect_data_dir(cfg).ready
    # Free space where the database lives (on the server, the same disk as the
    # data directory). Below the configured reserve, writes are refused anyway;
    # reporting it here lets the uptime monitor warn before that.
    checks["disk"] = internal_free_bytes(cfg) >= int(cfg.min_internal_free_gb * GB)
    checks["worker"] = bool(worker_status(cfg, app.state.session_factory)["alive"])
    if cfg.backup_max_age_hours > 0:
        age = latest_snapshot_age_hours(cfg.db_path.parent / "backups")
        checks["backup"] = age is not None and age <= cfg.backup_max_age_hours
    return checks


def _reapply_deletions(app: FastAPI) -> None:
    """Public mode start-up: make sure nothing deleted came back with a restored backup."""
    cfg: Settings = app.state.settings
    try:
        with session_scope(app.state.session_factory) as session:
            report = reapply_ledger(session, cfg)
        if report.added or report.repurged or report.rescheduled:
            log.warning(
                "Deletion ledger reapplied: %d entries added, %d objects deleted again, %d hidden again.",
                report.added,
                len(report.repurged),
                len(report.rescheduled),
            )
    except (DataDirError, DeletionError) as exc:
        # Storage offline: readiness reports it; the next start or the worker retries.
        log.error("Deletion ledger could not be reapplied: %s", exc)


app = create_app()
