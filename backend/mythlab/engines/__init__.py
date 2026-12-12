# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Local UCI engine infrastructure.

* ``uci``: one engine process, configured, health-checked and always cleaned up
* ``registry``: registered engines, identified by the SHA-256 of their binary
* ``profiles``: immutable engine configurations (threads, hash, search limit)
* ``slot``: at most one engine process at a time across the API and the worker
* ``checks``: benchmark and determinism check, run as background jobs
* ``analysis``: capped single-position analysis for the API and the CLI

Executables are never downloaded. An engine is a program the user installed
and registered by path.
"""
