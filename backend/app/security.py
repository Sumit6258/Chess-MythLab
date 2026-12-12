# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Request-level protection: caller identity, CSRF, rate limits, body size, headers.

Everything here is inert in local mode except the body-size limit, which only
refuses requests far larger than any legitimate one.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.deps import SessionDep, SettingsDep
from mythlab.access import Principal
from mythlab.access.identity import resolve_session
from mythlab.access.quotas import QuotaExceededError, RequestRateLimiter, client_key
from mythlab.config import Settings

SESSION_COOKIE = "mythlab_session"
BINDING_COOKIE = "mythlab_signin"
CLIENT_HEADER = "x-mythlab-client"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
UPLOAD_PATH = "/api/uploads"


def not_found(message: str = "Not found.") -> HTTPException:
    return HTTPException(status_code=404, detail={"type": "not_found", "message": message})


def client_address(request: Request, settings: Settings) -> str:
    if settings.trust_cloudflare_ip_header:
        forwarded = request.headers.get("cf-connecting-ip", "").strip()
        if forwarded and len(forwarded) <= 64:
            return forwarded
    return request.client.host if request.client else "unknown"


def get_principal(request: Request, session: SessionDep, settings: SettingsDep) -> Principal:
    if not settings.is_public:
        return Principal.local()
    cached: Principal | None = getattr(request.state, "principal", None)
    if cached is not None:
        return cached
    user = resolve_session(session, settings, request.cookies.get(SESSION_COOKIE))
    principal = (
        Principal.user(user.id, user.login)
        if user is not None
        else Principal.anonymous(client_key(client_address(request, settings), settings))
    )
    request.state.principal = principal
    return principal


PrincipalDep = Annotated[Principal, Depends(get_principal)]


def request_guard(request: Request, principal: PrincipalDep, settings: SettingsDep) -> None:
    """Applied to every API route. No-op in local mode."""
    if not settings.is_public:
        return
    if request.method not in SAFE_METHODS:
        origin = (request.headers.get("origin") or "").rstrip("/")
        if origin not in settings.origins or request.headers.get(CLIENT_HEADER) != "web":
            raise HTTPException(
                status_code=403,
                detail={
                    "type": "forbidden_origin",
                    "message": "This request must come from the Chess MythLab web application.",
                },
            )
    limiter: RequestRateLimiter = request.app.state.rate_limiter
    limit = (
        settings.rate_user_per_minute if principal.signed_in else settings.rate_anonymous_per_minute
    )
    limiter.hit(principal.quota_subject, limit)


def local_only(settings: SettingsDep) -> None:
    """Administrative and machine-level routes do not exist in public mode."""
    if settings.is_public:
        raise not_found()


def require_signed_in(principal: PrincipalDep) -> Principal:
    if principal.is_local or principal.signed_in:
        return principal
    raise HTTPException(
        status_code=401,
        detail={"type": "sign_in_required", "message": "Sign in with GitHub to use this feature."},
    )


SignedInDep = Annotated[Principal, Depends(require_signed_in)]


def quota_response_headers(exc: QuotaExceededError) -> dict[str, str]:
    return {"Retry-After": str(exc.retry_after)}


# ------------------------------------------------------------------ ASGI middleware


class BodySizeLimit:
    """Refuse oversized request bodies, by Content-Length and while streaming.

    Uploads get their own, larger limit; everything else gets
    ``max_request_bytes``. The limit is enforced again on the actual bytes
    received, so a missing or false Content-Length does not bypass it.
    """

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.default_limit = settings.max_request_bytes
        self.upload_limit = settings.user_upload_bytes + 64 * 1024

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self.upload_limit if scope["path"] == UPLOAD_PATH else self.default_limit
        for name, value in scope.get("headers", []):
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = -1
                if declared < 0 or declared > limit:
                    await _too_large(send, limit)
                    return
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _BodyTooLargeError
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _BodyTooLargeError:
            await _too_large(send, limit)


class _BodyTooLargeError(Exception):
    pass


async def _too_large(send: Send, limit: int) -> None:
    body = (
        '{"detail":{"type":"request_too_large","message":"The request is larger than the '
        f'limit of {limit // (1024 * 1024) or 1} MB."}}}}'
    ).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class SecurityHeaders:
    """Headers for API responses in public mode. The frontend's own headers live in Pages."""

    HEADERS = (
        (b"x-content-type-options", b"nosniff"),
        (b"referrer-policy", b"no-referrer"),
        (b"cache-control", b"no-store"),
        (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
        (b"cross-origin-resource-policy", b"same-site"),
        (b"x-frame-options", b"DENY"),
    )

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api"):
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                existing = {k.lower() for k, _ in message.get("headers", [])}
                extra = [(k, v) for k, v in self.HEADERS if k not in existing]
                message["headers"] = [*message.get("headers", []), *extra]
            await send(message)

        await self.app(scope, receive, send_with_headers)
