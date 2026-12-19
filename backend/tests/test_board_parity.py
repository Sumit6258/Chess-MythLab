# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""The browser rules fixture must stay in step with the backend rules.

frontend/src/board/parity.fixture.json holds python-chess's answers; the
frontend tests check the public site's browser rules against it. If this test
fails, a backend rule changed: regenerate the fixture with
``python -m tests.board_parity`` and run the frontend tests.
"""

from __future__ import annotations

from tests.board_parity import FIXTURE, render


def test_fixture_matches_the_backend_rules() -> None:
    assert FIXTURE.read_text(encoding="utf-8") == render(), (
        "frontend/src/board/parity.fixture.json is out of date: run `python -m tests.board_parity`"
    )
