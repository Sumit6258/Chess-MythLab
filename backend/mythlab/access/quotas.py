# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Rate limits and quotas for public mode.

Two mechanisms, both without Redis or any other service:

* ``RequestRateLimiter``: a per-minute ceiling on all API requests, kept in
  memory. Cheap enough to run on every request. It assumes one API process,
  which is how the public server runs (see docs/setup/DEPLOYMENT.md); a
  restart resets it, which is harmless for a per-minute limit.
* ``consume``: durable counters in SQLite for scarce resources (engine
  analyses per minute and per day, job runs per day). One atomic upsert per
  use; counters survive restarts, so a restart cannot be used to reset a daily
  quota.

Both raise ``QuotaExceededError`` with the number of seconds until the window
resets, which the API turns into ``429 Too Many Requests`` with
``Retry-After``.
"""

from __future__ import annotations

import hashlib
import math
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from mythlab.access.principal import Principal
from mythlab.config import Settings
from mythlab.database.models import QuotaUsageRecord

Window = Literal["minute", "day"]


class QuotaExceededError(Exception):
    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.retry_after = max(1, retry_after)


@dataclass(frozen=True, slots=True)
class Limit:
    metric: str
    window: Window
    limit: int
    label: str  # for messages: "engine analyses"


def window_start(window: Window, at: datetime | None = None) -> datetime:
    stamp = at or datetime.now(UTC)
    if window == "minute":
        return stamp.replace(second=0, microsecond=0)
    return stamp.replace(hour=0, minute=0, second=0, microsecond=0)


def _seconds_left(window: Window, start: datetime) -> int:
    length = timedelta(minutes=1) if window == "minute" else timedelta(days=1)
    return math.ceil((start + length - datetime.now(UTC)).total_seconds())


def usage(session: Session, subject: str, metric: str, window: Window) -> int:
    found = session.scalar(
        select(QuotaUsageRecord.count).where(
            QuotaUsageRecord.subject == subject,
            QuotaUsageRecord.metric == metric,
            QuotaUsageRecord.window_start == window_start(window),
        )
    )
    return int(found or 0)


def check(session: Session, subject: str, limits: list[Limit]) -> None:
    """Raise if any limit is already used up, without consuming anything."""
    for item in limits:
        if usage(session, subject, item.metric, item.window) >= item.limit:
            raise _exceeded(item)


def consume(session: Session, subject: str, limits: list[Limit]) -> None:
    """Check every limit, then count one use against each. All or nothing.

    The caller's transaction makes the check and the increments atomic: SQLite
    serialises writers, so two concurrent requests cannot both take the last
    unit of a quota.
    """
    check(session, subject, limits)
    for item in limits:
        stmt = insert(QuotaUsageRecord).values(
            subject=subject, metric=item.metric, window_start=window_start(item.window), count=1
        )
        session.execute(
            stmt.on_conflict_do_update(
                index_elements=["subject", "metric", "window_start"],
                set_={"count": QuotaUsageRecord.count + 1},
            )
        )


def _exceeded(item: Limit) -> QuotaExceededError:
    period = "minute" if item.window == "minute" else "day"
    return QuotaExceededError(
        f"Limit reached: {item.limit} {item.label} per {period}. Try again later.",
        _seconds_left(item.window, window_start(item.window)),
    )


def prune_old_usage(session: Session, keep_days: int = 3) -> None:
    cutoff = window_start("day") - timedelta(days=keep_days)
    session.execute(delete(QuotaUsageRecord).where(QuotaUsageRecord.window_start < cutoff))


# ------------------------------------------------------------------ tier limits


def analysis_limits(settings: Settings, principal: Principal) -> list[Limit]:
    if principal.is_local:
        return []
    if principal.signed_in:
        per_minute, per_day = settings.analysis_user_per_minute, settings.analysis_user_per_day
    else:
        per_minute = settings.analysis_anonymous_per_minute
        per_day = settings.analysis_anonymous_per_day
    return [
        Limit("analysis", "minute", per_minute, "engine analyses"),
        Limit("analysis", "day", per_day, "engine analyses"),
    ]


def job_run_limits(settings: Settings, principal: Principal) -> list[Limit]:
    if principal.is_local:
        return []
    return [Limit("job_run", "day", settings.user_job_runs_per_day, "background job runs")]


# ------------------------------------------------------------------ request rate


class RequestRateLimiter:
    """Sliding one-minute window per subject, in memory."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._last_sweep = time.monotonic()

    def hit(self, subject: str, limit: int) -> None:
        stamp = time.monotonic()
        with self._lock:
            if stamp - self._last_sweep > 300:
                self._sweep(stamp)
            hits = self._hits.setdefault(subject, deque())
            while hits and stamp - hits[0] >= 60.0:
                hits.popleft()
            if len(hits) >= limit:
                retry = math.ceil(60.0 - (stamp - hits[0]))
                raise QuotaExceededError(
                    f"Too many requests: the limit is {limit} per minute. Try again shortly.", retry
                )
            hits.append(stamp)

    def _sweep(self, stamp: float) -> None:
        self._last_sweep = stamp
        for key in [k for k, v in self._hits.items() if not v or stamp - v[-1] >= 60.0]:
            del self._hits[key]


# ------------------------------------------------------------------ client keys


def client_key(address: str, settings: Settings) -> str:
    """A salted hash of the client address, so raw IP addresses are never stored.

    The salt lives next to the database (created once, readable only by the
    service user). It is not a secret that protects anything critical; it keeps
    stored counters from being trivially mapped back to addresses.
    """
    salt = _salt(settings.db_path.parent / "client-key.salt")
    return hashlib.sha256(salt + address.encode("utf-8")).hexdigest()[:32]


_SALT_CACHE: dict[Path, bytes] = {}


def _salt(path: Path) -> bytes:
    cached = _SALT_CACHE.get(path)
    if cached is not None:
        return cached
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        value = secrets.token_bytes(32)
        try:
            with path.open("xb") as handle:
                handle.write(value)
            path.chmod(0o600)
        except FileExistsError:
            pass  # another process created it first; read theirs
    value = path.read_bytes()
    _SALT_CACHE[path] = value
    return value
