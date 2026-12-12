# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Shared fixtures.

Every test gets its own temporary database and data directory, built from a
``Settings`` object that ignores the developer's real ``.env``. Tests never
touch the real external drive.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import chess
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from mythlab.config import Settings

FIXTURES = Path(__file__).parent / "fixtures"
FAKE_ENGINE = Path(__file__).parent / "fake_uci_engine.py"


def make_settings(tmp_path: Path, **overrides: object) -> Settings:
    data_dir = tmp_path / "hdd"
    data_dir.mkdir(exist_ok=True)
    values: dict[str, object] = {
        "data_dir": data_dir,
        "db_path": tmp_path / "var" / "mythlab.db",
        "scratch_dir": tmp_path / "var" / "scratch",
        "repo_root": tmp_path,
        "frontend_dist": tmp_path / "no-frontend",
        "min_internal_free_gb": 0.5,
        "warn_internal_free_gb": 0.5,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:  # runs lifespan (migrations)
        yield test_client


def play(moves: str, fen: str = chess.STARTING_FEN) -> chess.Board:
    """Build a board from space-separated UCI moves."""
    board = chess.Board(fen)
    for uci in moves.split():
        board.push_uci(uci)
    return board


def write_fake_engine(folder: Path, mode: str = "normal") -> Path:
    """An executable wrapper that runs the scripted fake engine in ``mode``."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"fakefish-{mode}"
    state = folder / f"fakefish-{mode}.state"
    path.write_text(
        f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_ENGINE}" --mode {mode} --state "{state}"\n'
    )
    path.chmod(0o755)
    return path


@pytest.fixture
def fake_engine(tmp_path: Path) -> Callable[..., Path]:
    """Factory: ``fake_engine("crash_once")`` returns the path of a fake engine program."""
    return lambda mode="normal": write_fake_engine(tmp_path / "engines", mode)
