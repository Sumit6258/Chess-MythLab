# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""The Chess.com PubAPI client, against a fake transport (no network)."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from mythlab.sources.chesscom import (
    ChessComClient,
    ChessComError,
    HttpResponse,
    Month,
    months_between,
    user_agent,
    validate_username,
)

ARCHIVES = {
    "archives": [
        "https://api.chess.com/pub/player/hikaru/games/2026/02",
        "https://api.chess.com/pub/player/hikaru/games/2025/12",
        "https://evil.example/pub/player/hikaru/games/2026/03",
    ]
}


class FakeTransport:
    def __init__(self, *responses: HttpResponse) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, dict[str, str]]] = []

    def __call__(
        self, url: str, headers: dict[str, str], timeout: float, max_bytes: int
    ) -> HttpResponse:
        self.calls.append((url, dict(headers)))
        return self.responses.pop(0)


def ok(data: object, **headers: str) -> HttpResponse:
    return HttpResponse(
        200, {k.replace("_", "-"): v for k, v in headers.items()}, json.dumps(data).encode()
    )


def client(
    tmp_path: Path | None, transport: FakeTransport, **kw: object
) -> tuple[ChessComClient, list[float]]:
    sleeps: list[float] = []
    now = [0.0]

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        now[0] += seconds

    c = ChessComClient(
        cache_dir=tmp_path,
        contact="owner@example.org",
        transport=transport,
        sleep=sleep,
        clock=lambda: now[0],
        **kw,  # type: ignore[arg-type]
    )
    return c, sleeps


def test_username_validation() -> None:
    assert validate_username(" Hikaru ") == "hikaru"
    for bad in ["ab", "a" * 26, "../etc", "name space", "x/y", "é_name", ""]:
        with pytest.raises(ChessComError) as info:
            validate_username(bad)
        assert info.value.code == "invalid"


def test_months() -> None:
    assert Month.parse("2026-03") == Month(2026, 3)
    for bad in ["2026-13", "2026-3", "26-03", "march"]:
        with pytest.raises(ChessComError):
            Month.parse(bad)
    span = months_between(Month(2025, 11), Month(2026, 2))
    assert [str(m) for m in span] == ["2025-11", "2025-12", "2026-01", "2026-02"]
    with pytest.raises(ChessComError):
        months_between(Month(2026, 2), Month(2026, 1))


def test_user_agent_carries_contact() -> None:
    assert "+owner@example.org" in user_agent("owner@example.org")
    assert "no contact configured" in user_agent(None)
    assert user_agent(None).startswith("ChessMythLab/")


def test_archives_only_trusts_api_urls(tmp_path: Path) -> None:
    transport = FakeTransport(ok(ARCHIVES))
    c, _ = client(tmp_path, transport)
    assert c.archives("Hikaru") == [Month(2025, 12), Month(2026, 2)]
    url, headers = transport.calls[0]
    assert url == "https://api.chess.com/pub/player/hikaru/games/archives"
    assert headers["Accept-Encoding"] == "gzip"
    assert "owner@example.org" in headers["User-Agent"]


def test_requests_are_spaced_out(tmp_path: Path) -> None:
    transport = FakeTransport(ok({"games": []}), ok({"games": []}))
    c, sleeps = client(None, transport, min_interval=1.5)
    c.month_games("hikaru", Month(2026, 1))
    c.month_games("hikaru", Month(2026, 2))
    assert sleeps == [1.5]


def test_etag_revalidation_uses_the_cache(tmp_path: Path) -> None:
    games = {"games": [{"url": "https://www.chess.com/game/live/1", "pgn": "1. e4 *"}]}
    transport = FakeTransport(
        ok(games, etag='"abc"', last_modified="Mon, 01 Dec 2025 00:00:00 GMT")
    )
    c, _ = client(tmp_path, transport)
    assert c.month_games("hikaru", Month(2025, 12)) == games["games"]

    transport2 = FakeTransport(HttpResponse(304, {}, b""))
    c2, _ = client(tmp_path, transport2)
    assert c2.month_games("hikaru", Month(2025, 12)) == games["games"]
    headers = transport2.calls[0][1]
    assert headers["If-None-Match"] == '"abc"'
    assert headers["If-Modified-Since"].startswith("Mon, 01 Dec 2025")


def test_gzip_body_is_decoded(tmp_path: Path) -> None:
    body = gzip.compress(json.dumps({"games": [{"pgn": "1. d4 *"}]}).encode())
    transport = FakeTransport(HttpResponse(200, {"content-encoding": "gzip"}, body))
    c, _ = client(None, transport)
    assert c.month_games("hikaru", Month(2026, 1)) == [{"pgn": "1. d4 *"}]


def test_gzip_bomb_is_refused() -> None:
    body = gzip.compress(b"{" + b" " * 5000 + b"}")
    transport = FakeTransport(HttpResponse(200, {"content-encoding": "gzip"}, body))
    c, _ = client(None, transport, max_bytes=1000)
    with pytest.raises(ChessComError) as info:
        c.month_games("hikaru", Month(2026, 1))
    assert info.value.code == "too_large"


def test_oversized_body_is_refused() -> None:
    transport = FakeTransport(HttpResponse(200, {}, b"x" * 2001))
    c, _ = client(None, transport, max_bytes=2000)
    with pytest.raises(ChessComError) as info:
        c.month_games("hikaru", Month(2026, 1))
    assert info.value.code == "too_large"


def test_429_backs_off_then_succeeds() -> None:
    transport = FakeTransport(
        HttpResponse(429, {"retry-after": "7"}, b""),
        HttpResponse(429, {}, b""),
        ok({"games": []}),
    )
    c, sleeps = client(None, transport, min_interval=0)
    assert c.month_games("hikaru", Month(2026, 1)) == []
    assert sleeps == [7.0, 10.0]
    assert c.requests_made == 3


def test_429_gives_up_after_bounded_retries() -> None:
    transport = FakeTransport(*[HttpResponse(429, {"retry-after": "999"}, b"")] * 4)
    c, sleeps = client(None, transport, min_interval=0, retries=3)
    with pytest.raises(ChessComError) as info:
        c.month_games("hikaru", Month(2026, 1))
    assert info.value.code == "rate_limited"
    assert sleeps == [60.0, 60.0, 60.0]  # Retry-After is capped


def test_not_found_is_not_retried() -> None:
    transport = FakeTransport(HttpResponse(404, {}, b""))
    c, _ = client(None, transport)
    with pytest.raises(ChessComError) as info:
        c.archives("nobody_here")
    assert info.value.code == "not_found"
    assert c.requests_made == 1


def test_network_failure_is_reported() -> None:
    def broken(url: str, headers: dict[str, str], timeout: float, max_bytes: int) -> HttpResponse:
        raise OSError("connection refused")

    c = ChessComClient(cache_dir=None, transport=broken, sleep=lambda s: None, retries=1)
    with pytest.raises(ChessComError) as info:
        c.archives("hikaru")
    assert info.value.code == "unavailable"
    assert c.requests_made == 2


def test_unexpected_payloads(tmp_path: Path) -> None:
    for body in (b"<html>", b"[]", json.dumps({"games": "nope"}).encode()):
        c, _ = client(None, FakeTransport(HttpResponse(200, {}, body)))
        with pytest.raises(ChessComError) as info:
            c.month_games("hikaru", Month(2026, 1))
        assert info.value.code == "unavailable"
