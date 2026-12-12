# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Diagnostics report, including a fake UCI engine."""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

from mythlab.config import Settings
from mythlab.diagnostics import Level, build_report, directory_size, render_text
from tests.conftest import make_settings

FAKE_ENGINE = """#!{python}
import sys
for line in sys.stdin:
    cmd = line.strip()
    if cmd == "uci":
        print("id name FakeFish 1.0")
        print("id author Test")
        print("uciok", flush=True)
    elif cmd == "quit":
        break
"""


def test_report_has_every_section(settings: Settings) -> None:
    data = build_report(settings).to_dict()
    for key in (
        "system",
        "python",
        "cpu",
        "memory",
        "internal_storage",
        "data_dir",
        "pytorch",
        "stockfish",
        "syzygy",
        "sizes",
        "verdict",
    ):
        assert key in data
    json.dumps(data)  # must be serialisable for the API and --json
    assert data["memory"]["total_bytes"] > 0
    assert data["cpu"]["logical_cores"] >= 1


def test_low_internal_space_is_an_error(tmp_path: Path) -> None:
    report = build_report(make_settings(tmp_path, min_internal_free_gb=10_000_000))
    assert any(f.level is Level.ERROR and "safety reserve" in f.message for f in report.findings)


def test_uninitialised_data_dir_is_a_warning(settings: Settings) -> None:
    report = build_report(settings, include_sizes=False)
    assert any(f.level is Level.WARNING and "Data directory" in f.message for f in report.findings)
    assert "sizes" not in report.sections


def test_detects_a_uci_engine(tmp_path: Path) -> None:
    engine = tmp_path / "fakefish"
    engine.write_text(FAKE_ENGINE.format(python=sys.executable))
    engine.chmod(engine.stat().st_mode | stat.S_IEXEC)
    info = build_report(make_settings(tmp_path, stockfish_path=engine)).sections["stockfish"]
    assert info["starts"] is True
    assert info["id_name"] == "FakeFish 1.0"
    assert (info["threads"], info["hash_mb"]) == (1, 128)


def test_directory_size(tmp_path: Path) -> None:
    folder = tmp_path / "f"
    (folder / "sub").mkdir(parents=True)
    (folder / "sub" / "a.bin").write_bytes(b"x" * 10_000)
    size = directory_size(folder)
    assert size is not None
    assert size >= 10_000
    assert directory_size(tmp_path / "missing") is None


def test_text_rendering(settings: Settings) -> None:
    text = render_text(build_report(settings))
    assert text.startswith("Chess MythLab diagnostics")
    assert "Verdict" in text
