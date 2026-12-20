# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""A small, polite client for the Chess.com Published-Data API (PubAPI).

It reads one player's monthly game archives and nothing else. The rules come
from Chess.com's documentation of the API:

* Requests go one at a time. Serial access is not rate limited; parallel
  access may be answered with 429. A minimum gap between requests is kept as
  well, so an import never looks like a burst.
* A 429 or a server error is retried a few times with a growing wait (or the
  server's Retry-After), then reported. Nothing retries forever.
* Responses carry ETag and Last-Modified. They are cached under the data
  directory and revalidated, so a month that has not changed costs a 304.
* Chess.com asks for a recognisable User-Agent with contact details; the
  contact comes from the CHESSMYTHLAB_CHESSCOM_CONTACT setting.

Only https://api.chess.com/pub/player/... is ever requested, usernames are
validated before they reach a URL, and every response is size-limited. The
standard library does the HTTP, so there is no extra dependency.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import mythlab

API_ROOT = "https://api.chess.com/pub/player/"
# Chess.com usernames: letters, digits, underscores and hyphens.
USERNAME = re.compile(r"^[A-Za-z0-9_-]{3,25}$")
MONTH = re.compile(r"^(\d{4})-(\d{2})$")
_ARCHIVE_URL = re.compile(
    r"^https://api\.chess\.com/pub/player/[A-Za-z0-9_-]+/games/(\d{4})/(\d{2})$"
)

DEFAULT_MAX_BYTES = 64 * 1024 * 1024
DEFAULT_TIMEOUT = 30.0
DEFAULT_MIN_INTERVAL = 1.0
DEFAULT_RETRIES = 3
MAX_WAIT_SECONDS = 60.0


class ChessComError(Exception):
    """A request the lab could not complete, with a message fit for the owner."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True, order=True)
class Month:
    year: int
    month: int

    def __str__(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"

    @classmethod
    def parse(cls, text: str) -> Month:
        match = MONTH.fullmatch(text.strip())
        if not match or not 1 <= int(match.group(2)) <= 12:
            raise ChessComError(
                "invalid", f"Not a month: {text!r}. Use YYYY-MM, for example 2026-03."
            )
        return cls(int(match.group(1)), int(match.group(2)))


@dataclass(slots=True)
class HttpResponse:
    status: int
    headers: dict[str, str]
    body: bytes


Transport = Callable[[str, dict[str, str], float, int], HttpResponse]


def urllib_transport(
    url: str, headers: dict[str, str], timeout: float, max_bytes: int
) -> HttpResponse:
    """GET with urllib, reading at most max_bytes + 1 bytes of the body."""
    request = urllib.request.Request(url, headers=headers, method="GET")  # noqa: S310 - fixed https host
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            body = response.read(max_bytes + 1)
            return HttpResponse(
                response.status, {k.lower(): v for k, v in response.headers.items()}, body
            )
    except urllib.error.HTTPError as exc:  # 304, 404, 429, 5xx arrive here
        body = exc.read(64 * 1024) if exc.fp else b""
        return HttpResponse(exc.code, {k.lower(): v for k, v in (exc.headers or {}).items()}, body)


def validate_username(username: str) -> str:
    name = username.strip()
    if not USERNAME.fullmatch(name):
        raise ChessComError(
            "invalid",
            "A Chess.com username has 3 to 25 letters, digits, underscores or hyphens.",
        )
    return name.lower()


def user_agent(contact: str | None) -> str:
    who = f"+{contact.strip()}" if contact and contact.strip() else "no contact configured"
    return f"ChessMythLab/{mythlab.__version__} (local research lab; {who})"


def months_between(first: Month, last: Month) -> list[Month]:
    if last < first:
        raise ChessComError("invalid", f"The range ends ({last}) before it starts ({first}).")
    out: list[Month] = []
    year, month = first.year, first.month
    while (year, month) <= (last.year, last.month):
        out.append(Month(year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


@dataclass
class ChessComClient:
    """Reads archives for one player at a time; safe to reuse for many requests."""

    cache_dir: Path | None
    contact: str | None = None
    transport: Transport | None = None  # None: urllib, looked up at call time
    min_interval: float = DEFAULT_MIN_INTERVAL
    retries: int = DEFAULT_RETRIES
    timeout: float = DEFAULT_TIMEOUT
    max_bytes: int = DEFAULT_MAX_BYTES
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    requests_made: int = 0
    _last_request: float | None = field(default=None, repr=False)

    # ---------------------------------------------------------------- public

    def archives(self, username: str) -> list[Month]:
        """Months in which the player has games, oldest first."""
        name = validate_username(username)
        data = self._get_json(
            f"{API_ROOT}{name}/games/archives", name, "archives", what=f"player {username!r}"
        )
        urls = data.get("archives")
        if not isinstance(urls, list):
            raise ChessComError(
                "unavailable", "Chess.com returned an archive list in an unexpected format."
            )
        months = []
        for url in urls:
            match = _ARCHIVE_URL.fullmatch(str(url))
            if match:
                months.append(Month(int(match.group(1)), int(match.group(2))))
        return sorted(set(months))

    def month_games(self, username: str, month: Month) -> list[dict[str, Any]]:
        """All games of one month, as Chess.com's game objects."""
        name = validate_username(username)
        url = f"{API_ROOT}{name}/games/{month.year:04d}/{month.month:02d}"
        data = self._get_json(url, name, f"games-{month}", what=f"games of {month}")
        games = data.get("games")
        if not isinstance(games, list):
            raise ChessComError(
                "unavailable", f"Chess.com returned the games of {month} in an unexpected format."
            )
        return [g for g in games if isinstance(g, dict)]

    # ---------------------------------------------------------------- internals

    def _cache_paths(self, name: str, key: str) -> tuple[Path, Path] | None:
        if self.cache_dir is None:
            return None
        folder = self.cache_dir / name
        return folder / f"{key}.json", folder / f"{key}.meta.json"

    def _read_cache(self, paths: tuple[Path, Path] | None) -> tuple[bytes, dict[str, str]] | None:
        if paths is None:
            return None
        body_path, meta_path = paths
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            return body_path.read_bytes(), {k: str(v) for k, v in meta.items()}
        except (OSError, ValueError):
            return None

    def _write_cache(
        self, paths: tuple[Path, Path] | None, body: bytes, headers: dict[str, str]
    ) -> None:
        if paths is None:
            return
        body_path, meta_path = paths
        body_path.parent.mkdir(parents=True, exist_ok=True)
        meta = {k: headers[k] for k in ("etag", "last-modified") if headers.get(k)}
        for path, data in ((body_path, body), (meta_path, json.dumps(meta).encode())):
            partial = path.with_name(path.name + ".partial")
            partial.write_bytes(data)
            partial.replace(path)

    def _pace(self) -> None:
        if self._last_request is not None:
            wait = self.min_interval - (self.clock() - self._last_request)
            if wait > 0:
                self.sleep(wait)
        self._last_request = self.clock()

    def _decode(self, response: HttpResponse) -> bytes:
        body = response.body
        if len(body) > self.max_bytes:
            raise ChessComError(
                "too_large", "Chess.com sent more data than the import allows for one request."
            )
        if response.headers.get("content-encoding", "").lower() == "gzip":
            inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)
            body = inflater.decompress(body, self.max_bytes + 1)
            if len(body) > self.max_bytes or inflater.unconsumed_tail:
                raise ChessComError(
                    "too_large", "Chess.com sent more data than the import allows for one request."
                )
        return body

    def _get_json(self, url: str, name: str, key: str, *, what: str) -> dict[str, Any]:
        if not url.startswith(API_ROOT):  # pragma: no cover - URLs are built above
            raise ChessComError("invalid", "Only the Chess.com Published-Data API is used.")
        paths = self._cache_paths(name, key)
        cached = self._read_cache(paths)
        headers = {
            "User-Agent": user_agent(self.contact),
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
        }
        if cached:
            if cached[1].get("etag"):
                headers["If-None-Match"] = cached[1]["etag"]
            if cached[1].get("last-modified"):
                headers["If-Modified-Since"] = cached[1]["last-modified"]
        response = self._fetch(url, headers, what=what)
        if response.status == 304 and cached:
            body = cached[0]
        elif response.status == 304:
            raise ChessComError(
                "unavailable", f"Chess.com answered 304 for the {what} with no cached copy."
            )
        else:
            body = self._decode(response)
            self._write_cache(paths, body, response.headers)
        try:
            data = json.loads(body)
        except ValueError as exc:
            raise ChessComError(
                "unavailable", f"Chess.com returned something other than JSON for the {what}."
            ) from exc
        if not isinstance(data, dict):
            raise ChessComError(
                "unavailable", f"Chess.com returned the {what} in an unexpected format."
            )
        return data

    def _fetch(self, url: str, headers: dict[str, str], *, what: str) -> HttpResponse:
        """One logical GET: paced, with bounded retries. Returns a 200 or 304."""
        attempt = 0
        while True:
            self._pace()
            self.requests_made += 1
            try:
                send = self.transport or urllib_transport
                response = send(url, headers, self.timeout, self.max_bytes)
            except (OSError, TimeoutError) as exc:
                response = HttpResponse(0, {}, str(exc).encode())
            status = response.status
            if status in (200, 304):
                return response
            if status in (404, 410):
                raise ChessComError("not_found", f"Chess.com has no {what}.")
            retryable = status in (0, 429) or status >= 500
            if retryable and attempt < self.retries:
                self.sleep(self._wait(response, attempt))
                attempt += 1
                continue
            if status == 429:
                raise ChessComError(
                    "rate_limited", "Chess.com asked the lab to slow down (429). Try again later."
                )
            if status == 0:
                raise ChessComError(
                    "unavailable", "Chess.com could not be reached. Check the internet connection."
                )
            raise ChessComError("unavailable", f"Chess.com answered {status} for the {what}.")

    @staticmethod
    def _wait(response: HttpResponse, attempt: int) -> float:
        retry_after = response.headers.get("retry-after", "")
        if retry_after.isdigit():
            return min(float(retry_after), MAX_WAIT_SECONDS)
        return float(min(5.0 * 2**attempt, MAX_WAIT_SECONDS))
