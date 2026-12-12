# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Typed application settings.

Values come from environment variables prefixed ``CHESSMYTHLAB_`` or from the
repository's ``.env`` file. Nothing machine-specific (drive names, mount
points, user folders) is ever hardcoded; it only lives in the local ``.env`` file.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from pydantic import BeforeValidator, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_VAR_DIR = BACKEND_DIR / "var"


def _optional_path(value: Any) -> Any:
    """Treat empty strings as "not set".

    Without this, ``CHESSMYTHLAB_DATA_DIR=`` in ``.env`` would become
    ``Path("")``, which is the current directory: bulk data would silently land
    on internal storage. That is exactly the failure this project must avoid.
    """
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        return Path(stripped).expanduser()
    if isinstance(value, Path):
        return value.expanduser()
    return value


OptionalPath = Annotated[Path | None, BeforeValidator(_optional_path)]


class Settings(BaseSettings):
    """All runtime configuration in one validated object."""

    model_config = SettingsConfigDict(
        env_prefix="CHESSMYTHLAB_",
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Storage
    data_dir: OptionalPath = None
    db_path: Path = DEFAULT_VAR_DIR / "mythlab.db"
    scratch_dir: Path = DEFAULT_VAR_DIR / "scratch"
    max_scratch_gb: float = Field(default=1.0, gt=0)
    min_internal_free_gb: float = Field(default=2.0, ge=0.5)
    warn_internal_free_gb: float = Field(default=3.0, ge=0.5)

    # Engine. stockfish_path is offered first by `mythlab engine detect`;
    # engine_threads and engine_hash_mb are the values of each new engine's
    # default profile.
    stockfish_path: OptionalPath = None
    engine_threads: int = Field(default=1, ge=1, le=64)
    engine_hash_mb: int = Field(default=128, ge=16, le=4096)
    engine_max_hash_mb: int = Field(default=1024, ge=16, le=16384)
    engine_analyse_max_nodes: int = Field(default=2_000_000, ge=1_000, le=100_000_000)
    engine_analyse_timeout_seconds: float = Field(default=30.0, ge=1.0, le=600.0)
    engine_job_timeout_seconds: float = Field(default=300.0, ge=10.0, le=7200.0)

    # Worker
    worker_memory_ceiling_mb: int = Field(default=1500, ge=256, le=16384)

    # Optional resources
    syzygy_path: OptionalPath = None

    # Paths used for size reporting and static serving
    repo_root: Path = REPO_ROOT
    frontend_dist: Path = REPO_ROOT / "frontend" / "dist"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.db_path}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings. Tests construct ``Settings`` directly instead."""
    return Settings()
