# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Ownership and provenance metadata, defined once and reused everywhere."""

from mythlab.provenance.fingerprint import code_version, run_fingerprint
from mythlab.provenance.ownership import (
    COPYRIGHT,
    FOOTER,
    OWNER,
    PROJECT_NAME,
    TAGLINE,
    ownership_block,
)

__all__ = [
    "COPYRIGHT",
    "FOOTER",
    "OWNER",
    "PROJECT_NAME",
    "TAGLINE",
    "code_version",
    "ownership_block",
    "run_fingerprint",
]
