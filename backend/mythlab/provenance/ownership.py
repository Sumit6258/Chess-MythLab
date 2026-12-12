# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Single source of truth for project identity.

Every exporter (JSON, HTML, SVG, PNG, PDF) and every UI footer reads these
values from here, so the attribution can never drift between formats.

Ownership metadata is always kept *next to* chess data, never inside it:
PGN and FEN exports stay standard, and their provenance goes into a sidecar.
"""

from typing import Final

import mythlab

PROJECT_NAME: Final = "Chess MythLab"
TAGLINE: Final = "Don't just believe chess principles. Test them."
OWNER: Final = "Sumit Suman"
COPYRIGHT: Final = "Copyright © 2026 Sumit Suman. All rights reserved."
FOOTER: Final = "Chess MythLab | Created and maintained by Sumit Suman"


def ownership_block() -> dict[str, str]:
    """Return the ownership block embedded in exported metadata."""
    return {
        "project": PROJECT_NAME,
        "creator": OWNER,
        "owner": OWNER,
        "copyright": COPYRIGHT,
        "software": f"{PROJECT_NAME} {mythlab.__version__}",
    }
