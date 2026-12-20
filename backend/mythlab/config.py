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
from typing import Annotated, Any, Literal

from pydantic import BeforeValidator, Field, SecretStr, model_validator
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

    # Chess.com Published-Data API (local research lab only). Chess.com asks
    # clients to send contact details in the User-Agent; set an email address
    # or URL the API operators can use to reach the lab owner.
    chesscom_contact: str | None = Field(default=None, max_length=200)

    # Paths used for size reporting and static serving
    repo_root: Path = REPO_ROOT
    frontend_dist: Path = REPO_ROOT / "frontend" / "dist"

    # ------------------------------------------------------------ deployment mode
    # "local" is the single-user research application on one machine and keeps
    # every Phase 1 to 3 behaviour. "public" is the hosted service: identity,
    # ownership, quotas, route gating and redaction are switched on. One code
    # base serves both; nothing below changes local behaviour unless mode is
    # "public".
    mode: Literal["local", "public"] = "local"
    # Browser origins allowed to call the API with credentials (comma separated).
    # Public mode requires at least one; local mode ignores the value.
    allowed_origins: str = ""
    # Where the frontend lives, for redirects after sign-in (public mode).
    frontend_url: str = ""
    # The API's own public base URL, used to build the OAuth callback URL.
    public_api_url: str = ""
    # Use the CF-Connecting-IP header for the client address. Only safe when the
    # API is reachable solely through Cloudflare (the tunnel); off by default.
    trust_cloudflare_ip_header: bool = False
    # Sign-in sessions last this long without use; the cookie is always Secure.
    session_days: int = Field(default=14, ge=1, le=90)
    # Request bodies above this size are refused before they are read.
    # FEN-list datasets accept 2,000,000 characters, so the default leaves room.
    max_request_bytes: int = Field(default=4 * 1024 * 1024, ge=64 * 1024, le=64 * 1024 * 1024)

    # GitHub sign-in (public mode). Created and kept by the owner; never committed.
    github_client_id: str = ""
    github_client_secret: SecretStr = SecretStr("")

    # Public-mode limits. Engine values start deliberately low; raise them only
    # after `mythlab capacity` has measured the server (see DEPLOYMENT.md).
    rate_anonymous_per_minute: int = Field(default=60, ge=1, le=10_000)
    rate_user_per_minute: int = Field(default=120, ge=1, le=10_000)
    analysis_anonymous_per_minute: int = Field(default=4, ge=0, le=1_000)
    analysis_anonymous_per_day: int = Field(default=30, ge=0, le=100_000)
    analysis_anonymous_max_nodes: int = Field(default=200_000, ge=1_000, le=100_000_000)
    analysis_anonymous_max_multipv: int = Field(default=1, ge=1, le=5)
    analysis_user_per_minute: int = Field(default=10, ge=0, le=1_000)
    analysis_user_per_day: int = Field(default=200, ge=0, le=100_000)
    analysis_user_max_nodes: int = Field(default=500_000, ge=1_000, le=100_000_000)
    analysis_user_max_multipv: int = Field(default=3, ge=1, le=5)
    analysis_public_timeout_seconds: float = Field(default=10.0, ge=1.0, le=600.0)
    user_max_datasets: int = Field(default=3, ge=0, le=1_000)
    user_max_dataset_positions: int = Field(default=50_000, ge=100, le=10_000_000)
    # Experiments (Phase 4). Locking draws every unit and runs the position
    # checks, so the sample size per experiment is capped for visitors.
    user_max_experiments: int = Field(default=10, ge=0, le=1_000)
    user_max_experiment_units: int = Field(default=2_000, ge=10, le=20_000)
    user_storage_bytes: int = Field(default=200 * 1024**2, ge=1024**2, le=1024**4)
    user_upload_bytes: int = Field(default=25 * 1024**2, ge=64 * 1024, le=1024**3)
    user_queued_jobs: int = Field(default=3, ge=0, le=100)
    user_job_runs_per_day: int = Field(default=10, ge=0, le=10_000)
    public_job_max_seconds: float = Field(default=900.0, ge=30.0, le=86_400.0)
    # Public mode: removed objects are deleted permanently after this many days.
    deletion_grace_days: int = Field(default=7, ge=1, le=365)
    # Stated in the privacy notice: how long backups that may still contain
    # deleted data are kept before they expire.
    backup_retention_days: int = Field(default=30, ge=1, le=3650)
    # When above zero, /api/ready reports "backup": false if the newest nightly
    # database snapshot is older than this, so the uptime monitor notices a
    # failed backup. Enable it after the first nightly run (DEPLOYMENT.md).
    backup_max_age_hours: float = Field(default=0.0, ge=0.0, le=24 * 30)

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.db_path}"

    @property
    def is_public(self) -> bool:
        return self.mode == "public"

    @property
    def origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def github_configured(self) -> bool:
        return bool(self.github_client_id and self.github_client_secret.get_secret_value())

    @model_validator(mode="after")
    def _public_mode_requirements(self) -> Settings:
        """Public mode refuses to start half-configured.

        A public server without an origin list would either reject every browser
        request or, worse, tempt someone to allow all origins. Failing at start-up
        makes the missing value obvious.
        """
        if self.mode != "public":
            return self
        problems: list[str] = []
        if not self.origins:
            problems.append("CHESSMYTHLAB_ALLOWED_ORIGINS")
        if any(o == "*" for o in self.origins):
            problems.append("CHESSMYTHLAB_ALLOWED_ORIGINS must list exact origins, not '*'")
        if not self.frontend_url:
            problems.append("CHESSMYTHLAB_FRONTEND_URL")
        if not self.public_api_url:
            problems.append("CHESSMYTHLAB_PUBLIC_API_URL")
        if problems:
            raise ValueError("Public mode needs: " + "; ".join(problems) + ".")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings. Tests construct ``Settings`` directly instead."""
    return Settings()
