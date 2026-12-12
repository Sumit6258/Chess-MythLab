# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""The caller of a request and the ownership rules that follow from it.

Three kinds of caller exist:

* ``local``: the single user of a local installation. Sees and changes
  everything, exactly as in Phases 1 to 3.
* ``anonymous``: a public visitor without an account. Sees curated public
  content only and changes nothing that is stored.
* ``user``: a public visitor signed in with GitHub. Sees curated content and
  their own content, and changes only their own.

The administrator never appears here: administration happens on the server
through the command line, not through the web API.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

LOCAL_OWNER = "local"
PUBLIC_OWNER = "public"

Tier = Literal["local", "anonymous", "signed_in"]


class AccessDeniedError(LookupError):
    """The object does not exist for this caller.

    Raised for both "missing" and "belongs to someone else", and answered with
    404 in both cases, so object IDs cannot be probed.
    """


@dataclass(frozen=True, slots=True)
class Principal:
    kind: Literal["local", "anonymous", "user"]
    user_id: str | None = None
    login: str | None = None
    # Quota subject for anonymous callers: a salted hash of the client address.
    client_key: str | None = None

    @classmethod
    def local(cls) -> Principal:
        return cls(kind="local")

    @classmethod
    def anonymous(cls, client_key: str) -> Principal:
        return cls(kind="anonymous", client_key=client_key)

    @classmethod
    def user(cls, user_id: str, login: str) -> Principal:
        return cls(kind="user", user_id=user_id, login=login)

    @property
    def tier(self) -> Tier:
        if self.kind == "local":
            return "local"
        return "signed_in" if self.kind == "user" else "anonymous"

    @property
    def is_local(self) -> bool:
        return self.kind == "local"

    @property
    def signed_in(self) -> bool:
        return self.kind == "user"

    @property
    def owner_id(self) -> str | None:
        """The owner ID this caller writes new objects under, if it may write at all."""
        if self.kind == "local":
            return LOCAL_OWNER
        return self.user_id if self.kind == "user" else None

    @property
    def quota_subject(self) -> str:
        if self.kind == "user":
            return f"user:{self.user_id}"
        if self.kind == "anonymous":
            return f"ip:{self.client_key}"
        return "local"


def visible_owners(principal: Principal) -> list[str] | None:
    """Owner IDs whose objects this caller may read; ``None`` means no restriction."""
    if principal.is_local:
        return None
    owners = [PUBLIC_OWNER]
    if principal.user_id:
        owners.append(principal.user_id)
    return owners


def can_view(principal: Principal, owner_id: str) -> bool:
    allowed = visible_owners(principal)
    return allowed is None or owner_id in allowed


def can_modify(principal: Principal, owner_id: str) -> bool:
    """Curated public content is changed only by the administrator, on the server."""
    if principal.is_local:
        return True
    return principal.user_id is not None and owner_id == principal.user_id


def default_owner(public_mode: bool) -> str:
    """Owner for objects created from the command line (by the administrator)."""
    return PUBLIC_OWNER if public_mode else LOCAL_OWNER
