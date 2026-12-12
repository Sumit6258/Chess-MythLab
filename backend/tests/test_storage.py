# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Data-directory contract, atomic writes, crash recovery and space guards."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from mythlab.config import Settings
from mythlab.storage import (
    LAYOUT_DIRS,
    MARKER_NAME,
    DataDirError,
    DataDirState,
    InsufficientSpaceError,
    atomic_writer,
    ensure_internal_headroom,
    init_data_dir,
    inspect_data_dir,
    run_doctor,
    write_text_atomic,
)
from mythlab.storage import datadir as datadir_module
from tests.conftest import make_settings


@pytest.fixture
def separate_device(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pretend the data directory is on another disk (temp dirs never are)."""
    monkeypatch.setattr(datadir_module, "_same_device", lambda _a, _b: False)


class TestSettings:
    def test_empty_data_dir_means_not_set(self, tmp_path: Path) -> None:
        settings = make_settings(tmp_path, data_dir="")
        assert settings.data_dir is None
        assert inspect_data_dir(settings).state is DataDirState.NOT_CONFIGURED

    def test_home_is_expanded(self, tmp_path: Path) -> None:
        settings = make_settings(tmp_path, data_dir="~/somewhere")
        assert settings.data_dir is not None
        assert "~" not in str(settings.data_dir)


class TestInspect:
    def test_missing(self, tmp_path: Path) -> None:
        state = inspect_data_dir(make_settings(tmp_path, data_dir=tmp_path / "unplugged"))
        assert state.state is DataDirState.MISSING
        assert "does not exist" in state.message

    def test_not_a_directory(self, tmp_path: Path) -> None:
        file = tmp_path / "file"
        file.write_text("x")
        assert inspect_data_dir(make_settings(tmp_path, data_dir=file)).state is (
            DataDirState.NOT_A_DIRECTORY
        )

    def test_uninitialised(self, settings: Settings) -> None:
        status = inspect_data_dir(settings)
        assert status.state is DataDirState.UNINITIALISED
        assert status.free_bytes is not None

    @pytest.mark.parametrize(
        "content",
        [
            "not json",
            json.dumps({"datadir_id": "wrong"}),
            json.dumps({"datadir_id": "x_1", "created_at": "now", "layout_version": 1}),
        ],
    )
    def test_invalid_marker(self, settings: Settings, content: str) -> None:
        assert settings.data_dir is not None
        (settings.data_dir / MARKER_NAME).write_text(content)
        assert inspect_data_dir(settings).state is DataDirState.MARKER_INVALID

    @pytest.mark.skipif(
        hasattr(os, "geteuid") and os.geteuid() == 0, reason="root ignores file permissions"
    )
    def test_not_writable(self, settings: Settings, separate_device: None) -> None:
        init_data_dir(settings)
        assert settings.data_dir is not None
        settings.data_dir.chmod(0o555)
        try:
            assert inspect_data_dir(settings).state is DataDirState.NOT_WRITABLE
        finally:
            settings.data_dir.chmod(0o755)


class TestInit:
    def test_creates_marker_and_layout(self, settings: Settings, separate_device: None) -> None:
        marker = init_data_dir(settings)
        assert settings.data_dir is not None
        assert marker.datadir_id.startswith("dd_")
        assert all((settings.data_dir / name).is_dir() for name in LAYOUT_DIRS)
        saved = json.loads((settings.data_dir / MARKER_NAME).read_text())
        assert saved["datadir_id"] == marker.datadir_id
        assert saved["owner"] == "Sumit Suman"
        assert inspect_data_dir(settings).ready

    def test_is_idempotent(self, settings: Settings, separate_device: None) -> None:
        assert init_data_dir(settings).datadir_id == init_data_dir(settings).datadir_id

    def test_never_creates_a_missing_folder(self, tmp_path: Path, separate_device: None) -> None:
        target = tmp_path / "Volumes" / "ChessHDD" / "data"
        with pytest.raises(DataDirError) as info:
            init_data_dir(make_settings(tmp_path, data_dir=target))
        assert info.value.status.state is DataDirState.MISSING
        assert not target.exists()

    def test_refuses_internal_disk_by_default(self, settings: Settings) -> None:
        with pytest.raises(DataDirError, match="same disk"):
            init_data_dir(settings)
        assert settings.data_dir is not None
        assert not (settings.data_dir / MARKER_NAME).exists()
        init_data_dir(settings, allow_same_device=True)  # explicit opt-in works

    def test_never_overwrites_a_bad_marker(self, settings: Settings, separate_device: None) -> None:
        assert settings.data_dir is not None
        (settings.data_dir / MARKER_NAME).write_text("garbage")
        with pytest.raises(DataDirError):
            init_data_dir(settings)
        assert (settings.data_dir / MARKER_NAME).read_text() == "garbage"


class TestAtomicWrites:
    def test_writes_and_leaves_no_partial(self, tmp_path: Path) -> None:
        target = tmp_path / "out.json"
        write_text_atomic(target, "hello")
        assert target.read_text() == "hello"
        assert list(tmp_path.iterdir()) == [target]

    def test_error_keeps_old_content(self, tmp_path: Path) -> None:
        target = tmp_path / "out.txt"
        target.write_text("old")
        with pytest.raises(RuntimeError), atomic_writer(target) as handle:
            handle.write(b"half of the new")
            raise RuntimeError("boom")
        assert target.read_text() == "old"
        assert list(tmp_path.iterdir()) == [target]

    def test_refuses_when_partial_exists(self, tmp_path: Path) -> None:
        target = tmp_path / "out.txt"
        (tmp_path / "out.txt.partial").write_text("left by a crash")
        with pytest.raises(FileExistsError), atomic_writer(target):
            pass

    def test_hard_crash_leaves_target_intact_and_doctor_reports_it(
        self, settings: Settings, separate_device: None
    ) -> None:
        """Simulate a power cut: the process dies without any cleanup."""
        init_data_dir(settings)
        assert settings.data_dir is not None
        target = settings.data_dir / "datasets" / "manifest.json"
        target.write_text("previous good manifest")
        script = textwrap.dedent(
            f"""
            import os
            from pathlib import Path
            from mythlab.storage import atomic_writer
            with atomic_writer(Path({str(target)!r})) as handle:
                handle.write(b"incomplete")
                handle.flush()
                os._exit(1)  # no exception handling, no finally blocks
            """
        )
        result = subprocess.run([sys.executable, "-c", script], check=False)
        assert result.returncode == 1
        assert target.read_text() == "previous good manifest"

        report = run_doctor(settings)
        assert not report.healthy
        assert [o.relpath for o in report.orphans] == [str(Path("datasets/manifest.json.partial"))]
        # The doctor reports; it never deletes.
        assert (settings.data_dir / "datasets" / "manifest.json.partial").exists()

    def test_doctor_ignores_macos_metadata(self, settings: Settings, separate_device: None) -> None:
        init_data_dir(settings)
        assert settings.data_dir is not None
        (settings.data_dir / "._manifest.json").write_bytes(b"\x00")
        spotlight = settings.data_dir / ".Spotlight-V100"
        spotlight.mkdir()
        (spotlight / "store.partial").write_text("not ours")
        report = run_doctor(settings)
        assert report.healthy
        assert report.appledouble_files == 1


class TestGuard:
    def test_allows_small_writes(self, settings: Settings) -> None:
        ensure_internal_headroom(settings, 1024)

    def test_refuses_when_reserve_would_be_breached(self, tmp_path: Path) -> None:
        greedy = make_settings(tmp_path, min_internal_free_gb=10_000_000)
        with pytest.raises(InsufficientSpaceError, match="must stay"):
            ensure_internal_headroom(greedy, 1)
