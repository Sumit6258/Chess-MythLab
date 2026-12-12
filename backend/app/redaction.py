# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""What public visitors must never see: server paths, raw errors, internals.

Local mode shows everything, because the only reader is the person who owns
the machine. Public mode removes file-system paths and replaces internal
error text with a short reference the administrator can look up in the logs.
"""

from __future__ import annotations

import re
from typing import Any

PATH_KEYS = frozenset({"path", "binary_path", "moved_to", "file_path", "source_path"})
_ABSOLUTE_PATH = re.compile(r"(?:(?<=\s)|^|(?<=['\"(]))(/[^\s'\"),]+)")


def strip_paths(value: Any) -> Any:
    """Remove path-valued keys at any depth and mask absolute paths inside strings."""
    if isinstance(value, dict):
        return {k: strip_paths(v) for k, v in value.items() if k not in PATH_KEYS}
    if isinstance(value, list):
        return [strip_paths(v) for v in value]
    if isinstance(value, str):
        return mask_paths(value)
    return value


def mask_paths(text: str) -> str:
    return _ABSOLUTE_PATH.sub("[server path]", text)


def job_for_public(job: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = strip_paths(job)
    if out.get("status") == "failed":
        out["status_reason"] = (
            f"The job failed on the server. Reference for the administrator: {out['id']}."
        )
    return out


def engine_for_public(
    engine: dict[str, Any], visible_profiles: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "id": engine["id"],
        "display_name": engine["display_name"],
        "uci_id_name": engine["uci_id_name"],
        "uci_id_author": engine["uci_id_author"],
        "binary_sha256": engine["binary_sha256"],
        "status": engine["status"],
        "registered_at": engine.get("registered_at"),
        "last_ok_at": engine.get("last_ok_at"),
        "last_error": None,
        "profiles": visible_profiles,
    }


def dataset_for_public(dataset: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = strip_paths(dataset)
    if out.get("unavailable_reason") and out.get("status") != "removed":
        out["unavailable_reason"] = "This dataset is temporarily unavailable on the server."
    return out
