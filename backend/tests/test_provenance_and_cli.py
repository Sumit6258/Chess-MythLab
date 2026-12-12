# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Ownership metadata, source headers and the CLI."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

import mythlab
from mythlab.cli import main
from mythlab.config import Settings
from mythlab.provenance import COPYRIGHT, OWNER, ownership_block, run_fingerprint

BACKEND = Path(__file__).resolve().parents[1]
HEADER = "# Copyright © 2026 Sumit Suman. All rights reserved."


def test_ownership_block() -> None:
    block = ownership_block()
    assert block["owner"] == block["creator"] == OWNER == "Sumit Suman"
    assert block["copyright"] == COPYRIGHT


def test_fingerprint_is_serialisable() -> None:
    fp = run_fingerprint({"seed": 7})
    json.dumps(fp)
    assert fp["ownership"]["owner"] == "Sumit Suman"
    assert fp["extra"] == {"seed": 7}
    assert fp["packages"]["chess"] is not None


def test_package_metadata_names_the_author() -> None:
    meta = tomllib.loads((BACKEND / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert meta["authors"] == [{"name": "Sumit Suman"}]
    assert meta["version"] == mythlab.__version__


@pytest.mark.parametrize(
    "path",
    sorted(
        p.relative_to(BACKEND)
        for folder in ("mythlab", "app", "migrations", "tests")
        for p in (BACKEND / folder).rglob("*.py")
    ),
    ids=str,
)
def test_every_source_file_has_the_copyright_header(path: Path) -> None:
    head = (BACKEND / path).read_text(encoding="utf-8").splitlines()[:3]
    assert HEADER in head, f"{path} is missing the copyright header"


class TestCli:
    def test_version(self, capsys: pytest.CaptureFixture[str], settings: Settings) -> None:
        assert main(["version"], settings) == 0
        assert "Sumit Suman" in capsys.readouterr().out

    def test_position_inspect(self, capsys: pytest.CaptureFixture[str], settings: Settings) -> None:
        assert main(["position", "inspect", "4k3/8/8/8/8/8/8/4K3 w - - 0 1"], settings) == 0
        assert json.loads(capsys.readouterr().out)["features"]["phase"] == 0.0

    def test_position_inspect_rejects_bad_fen(
        self, capsys: pytest.CaptureFixture[str], settings: Settings
    ) -> None:
        assert main(["position", "inspect", "nonsense"], settings) == 1
        assert "malformed" in capsys.readouterr().err

    def test_storage_status_exit_code(self, settings: Settings) -> None:
        assert main(["storage", "status"], settings) == 1  # uninitialised

    def test_diagnose_json(self, capsys: pytest.CaptureFixture[str], settings: Settings) -> None:
        main(["diagnose", "--json", "--no-sizes"], settings)
        assert "verdict" in json.loads(capsys.readouterr().out)
