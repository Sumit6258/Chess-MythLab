# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""GitHub sign-in and server-side sessions (public mode).

Flow (OAuth 2.0 authorization code with PKCE, RFC 7636):

1. ``begin_sign_in`` creates a random ``state``, a PKCE verifier and a browser
   binding value. The state and verifier are stored server side; the binding
   value goes into a short-lived HttpOnly cookie. The browser is sent to GitHub.
2. GitHub sends the browser back with ``code`` and ``state``.
   ``complete_sign_in`` accepts the state only once, only within ten minutes,
   and only from the browser holding the matching binding cookie (this stops
   login CSRF). It exchanges the code with the stored verifier, reads the
   GitHub user ID and login, and discards the access token immediately.
3. A session is created. The cookie holds 32 random bytes; the database holds
   only their SHA-256, so a copy of the database cannot be replayed as cookies.

No OAuth scope is requested: the public profile is enough, and no email
address is read or stored. The HTTP calls use the standard library, so no
OAuth or HTTP client dependency is needed.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from mythlab.config import Settings
from mythlab.database.models import OAuthStateRecord, SessionRecord, UserRecord
from mythlab.jobs.queue import aware, new_id, now

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"  # noqa: S105 - a URL, not a secret
GITHUB_USER_URL = "https://api.github.com/user"
STATE_TTL = timedelta(minutes=10)
SESSION_TOUCH_INTERVAL = timedelta(hours=1)
HTTP_TIMEOUT_SECONDS = 10.0
DEFAULT_RETURN_TO = "/#/explorer"
_RETURN_TO = re.compile(r"^/(?!/)[A-Za-z0-9/#?&=._~%+-]{0,299}$")


class SignInError(ValueError):
    """Sign-in could not be completed. The message is safe to show."""


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def safe_return_to(value: str | None) -> str:
    """Only a path on the frontend's own origin; never another host (open redirect)."""
    if value and _RETURN_TO.match(value) and "\\" not in value:
        return value
    return DEFAULT_RETURN_TO


def callback_url(settings: Settings) -> str:
    return settings.public_api_url.rstrip("/") + "/api/auth/github/callback"


def pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


# ------------------------------------------------------------------ GitHub HTTP


@dataclass(frozen=True, slots=True)
class GitHubUser:
    github_id: int
    login: str


class GitHubClient(Protocol):
    def exchange_code(self, code: str, verifier: str, redirect_uri: str) -> str: ...

    def fetch_user(self, access_token: str) -> GitHubUser: ...


class UrllibGitHubClient:
    """The two GitHub calls sign-in needs, with timeouts and no token storage."""

    def __init__(self, settings: Settings) -> None:
        self._client_id = settings.github_client_id
        self._secret = settings.github_client_secret.get_secret_value()

    def _json(self, request: urllib.request.Request) -> dict[str, Any]:
        try:
            with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URLs
                body = json.loads(response.read(1_000_000).decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise SignInError("GitHub could not be reached. Try again in a moment.") from exc
        if not isinstance(body, dict):
            raise SignInError("GitHub returned an unexpected answer.")
        return body

    def exchange_code(self, code: str, verifier: str, redirect_uri: str) -> str:
        data = urllib.parse.urlencode(
            {
                "client_id": self._client_id,
                "client_secret": self._secret,
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": verifier,
            }
        ).encode("ascii")
        request = urllib.request.Request(
            GITHUB_TOKEN_URL,
            data=data,
            method="POST",
            headers={"Accept": "application/json", "User-Agent": "Chess-MythLab"},
        )
        body = self._json(request)
        token = body.get("access_token")
        if not isinstance(token, str) or not token:
            raise SignInError("GitHub did not accept the sign-in. Start again.")
        return token

    def fetch_user(self, access_token: str) -> GitHubUser:
        request = urllib.request.Request(
            GITHUB_USER_URL,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {access_token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "Chess-MythLab",
            },
        )
        body = self._json(request)
        github_id, login = body.get("id"), body.get("login")
        if not isinstance(github_id, int) or not isinstance(login, str) or not login:
            raise SignInError("GitHub returned an incomplete profile.")
        return GitHubUser(github_id=github_id, login=login[:100])


# ------------------------------------------------------------------ sign-in


@dataclass(frozen=True, slots=True)
class SignInStart:
    authorize_url: str
    binding: str


def begin_sign_in(session: Session, settings: Settings, return_to: str | None) -> SignInStart:
    if not settings.github_configured:
        raise SignInError("Sign-in is not configured on this server.")
    session.execute(delete(OAuthStateRecord).where(OAuthStateRecord.created_at < now() - STATE_TTL))
    state = secrets.token_urlsafe(32)
    binding = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    session.add(
        OAuthStateRecord(
            state_hash=_sha256(state),
            binding_hash=_sha256(binding),
            code_verifier=verifier,
            return_to=safe_return_to(return_to),
            created_at=now(),
        )
    )
    query = urllib.parse.urlencode(
        {
            "client_id": settings.github_client_id,
            "redirect_uri": callback_url(settings),
            "state": state,
            "code_challenge": pkce_challenge(verifier),
            "code_challenge_method": "S256",
            "allow_signup": "true",
        }
    )
    return SignInStart(authorize_url=f"{GITHUB_AUTHORIZE_URL}?{query}", binding=binding)


def complete_sign_in(
    session: Session,
    settings: Settings,
    client: GitHubClient,
    *,
    code: str,
    state: str,
    binding: str | None,
) -> tuple[UserRecord, str]:
    """Validate the callback, create or update the user. Returns (user, return_to)."""
    record = session.get(OAuthStateRecord, _sha256(state))
    if record is None:
        raise SignInError("This sign-in link has expired or was already used. Start again.")
    session.delete(record)  # single use, whatever happens next
    session.flush()
    created = aware(record.created_at)
    if created is None or now() - created > STATE_TTL:
        raise SignInError("This sign-in link has expired. Start again.")
    if not binding or not hmac.compare_digest(_sha256(binding), record.binding_hash):
        raise SignInError("Sign-in must finish in the browser that started it. Start again.")
    token = client.exchange_code(code, record.code_verifier, callback_url(settings))
    profile = client.fetch_user(token)
    del token  # never stored
    user = session.scalars(
        select(UserRecord).where(UserRecord.github_id == profile.github_id)
    ).one_or_none()
    if user is None:
        user = UserRecord(
            id=new_id("usr"),
            github_id=profile.github_id,
            login=profile.login,
            status="active",
            created_at=now(),
            last_login_at=now(),
        )
        session.add(user)
    else:
        user.login = profile.login
        user.last_login_at = now()
    session.flush()
    return user, record.return_to


# ------------------------------------------------------------------ sessions


def create_session(session: Session, settings: Settings, user_id: str) -> str:
    """Create a session and return the raw cookie value (never stored)."""
    raw = secrets.token_urlsafe(32)
    stamp = now()
    session.add(
        SessionRecord(
            id_hash=_sha256(raw),
            user_id=user_id,
            created_at=stamp,
            expires_at=stamp + timedelta(days=settings.session_days),
            last_seen_at=stamp,
        )
    )
    session.flush()
    return raw


def resolve_session(session: Session, settings: Settings, raw: str | None) -> UserRecord | None:
    """The signed-in user for a cookie value, extending the session while it is used."""
    if not raw or len(raw) > 200:
        return None
    record = session.get(SessionRecord, _sha256(raw))
    if record is None:
        return None
    stamp = now()
    expires = aware(record.expires_at)
    if expires is None or expires <= stamp:
        session.delete(record)
        return None
    user = session.get(UserRecord, record.user_id)
    if user is None:
        session.delete(record)
        return None
    seen = aware(record.last_seen_at)
    if seen is None or stamp - seen > SESSION_TOUCH_INTERVAL:
        record.last_seen_at = stamp
        record.expires_at = stamp + timedelta(days=settings.session_days)
    return user


def end_session(session: Session, raw: str | None) -> None:
    if raw:
        session.execute(delete(SessionRecord).where(SessionRecord.id_hash == _sha256(raw)))


def end_all_sessions(session: Session, user_id: str) -> int:
    result = session.execute(delete(SessionRecord).where(SessionRecord.user_id == user_id))
    return int(getattr(result, "rowcount", 0) or 0)


def purge_expired_sessions(session: Session) -> None:
    stamp = datetime.now(UTC)
    session.execute(delete(SessionRecord).where(SessionRecord.expires_at < stamp))
    session.execute(delete(OAuthStateRecord).where(OAuthStateRecord.created_at < stamp - STATE_TTL))
