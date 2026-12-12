# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Access control for public mode: who is asking, what they may see, how much they may use.

Local mode never needs any of this; every helper here returns the permissive
answer when the settings say ``mode == "local"``, so the research application
on one machine behaves exactly as before.
"""

from mythlab.access.principal import (
    LOCAL_OWNER,
    PUBLIC_OWNER,
    AccessDeniedError,
    Principal,
    Tier,
    can_modify,
    can_view,
    default_owner,
    visible_owners,
)

__all__ = [
    "LOCAL_OWNER",
    "PUBLIC_OWNER",
    "AccessDeniedError",
    "Principal",
    "Tier",
    "can_modify",
    "can_view",
    "default_owner",
    "visible_owners",
]
