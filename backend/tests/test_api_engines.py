# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Engine API routes, against the scripted fake engine."""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from mythlab.config import Settings
from mythlab.engines.slot import engine_slot
from tests.conftest import make_settings

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake engine wrapper is a shell script"
)

FEN = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"


@pytest.fixture
def engine_path(fake_engine: Callable[..., Path]) -> Path:
    return fake_engine()


@pytest.fixture
def api(tmp_path: Path, engine_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings(tmp_path, stockfish_path=engine_path))) as client:
        yield client


def registered(api: TestClient, path: Path) -> dict:
    response = api.post("/api/engines", json={"path": str(path)})
    assert response.status_code == 201, response.text
    return response.json()["engine"]


def test_candidates_register_list_and_detail(api: TestClient, engine_path: Path) -> None:
    assert api.get("/api/engines/candidates").json()[0]["path"] == str(engine_path)
    engine = registered(api, engine_path)
    assert engine["uci_id_name"] == "FakeFish 1.0"
    assert "Hash" in engine["options"]
    again = api.post("/api/engines", json={"path": str(engine_path)}).json()
    assert again["created"] is False
    listed = api.get("/api/engines").json()
    assert [e["id"] for e in listed] == [engine["id"]]
    assert listed[0]["profiles"][0]["name"] == "default"
    assert api.get(f"/api/engines/{engine['id']}").json()["checks"] == []


def test_analyse_and_errors(api: TestClient, engine_path: Path) -> None:
    engine = registered(api, engine_path)
    url = f"/api/engines/{engine['id']}/analyse"
    result = api.post(url, json={"fen": FEN, "multipv": 3, "nodes": 20_000})
    assert result.status_code == 200, result.text
    body = result.json()
    assert len(body["lines"]) == 3
    assert body["limit"]["value"] == 20_000
    assert body["turn"] == "white"
    assert (
        api.post(url, json={"fen": "rubbish rubbish"}).json()["detail"]["type"] == "analysis_error"
    )
    assert api.post(url, json={"fen": FEN, "multipv": 9}).status_code == 422
    assert api.post(url, json={"fen": FEN, "colour": "white"}).status_code == 422
    missing = api.post("/api/engines/eng_nope/analyse", json={"fen": FEN})
    assert missing.status_code == 404
    assert missing.json()["detail"]["type"] == "engine_error"


def test_profiles(api: TestClient, engine_path: Path) -> None:
    engine = registered(api, engine_path)
    url = f"/api/engines/{engine['id']}/profiles"
    created = api.post(url, json={"name": "deep", "limit_value": 1_000_000, "multipv": 2})
    assert created.status_code == 201
    assert created.json()["reproducible"] is True
    timed = api.post(url, json={"name": "fast", "limit_type": "time", "limit_value": 100}).json()
    assert timed["reproducible"] is False
    duplicate = api.post(url, json={"name": "deep"})
    assert duplicate.status_code == 422
    assert "already has a profile" in duplicate.json()["detail"]["message"]
    assert api.post(url, json={"name": "x", "hash_mb": 99_999}).status_code == 422


def test_checks_queue_jobs_with_labels(api: TestClient, engine_path: Path) -> None:
    engine = registered(api, engine_path)
    response = api.post(
        f"/api/engines/{engine['id']}/checks", json={"kind": "bench", "nodes": 20_000}
    )
    assert response.status_code == 202
    job = api.get(f"/api/jobs/{response.json()['job_id']}").json()
    assert job["type"] == "engine.bench"
    assert job["status"] == "queued"
    assert job["payload"]["label"] == "Benchmark: FakeFish 1.0 (default)"
    assert (
        api.post(f"/api/engines/{engine['id']}/checks", json={"kind": "bogus"}).status_code == 422
    )


def test_busy_changed_crashed_and_retired(
    api: TestClient, tmp_path: Path, fake_engine: Callable[..., Path]
) -> None:
    good_path = fake_engine()
    engine = registered(api, good_path)
    url = f"/api/engines/{engine['id']}/analyse"
    settings: Settings = api.app.state.settings  # type: ignore[attr-defined]
    with engine_slot(settings, holder="worker job job_test"):
        busy = api.post(url, json={"fen": FEN})
    assert busy.status_code == 409
    assert "worker job job_test" in busy.json()["detail"]["message"]

    crashing = registered(api, fake_engine("crash_on_go"))
    crashed = api.post(f"/api/engines/{crashing['id']}/analyse", json={"fen": FEN})
    assert crashed.status_code == 502
    assert api.get(f"/api/engines/{crashing['id']}").json()["last_error"]

    log = api.get(f"/api/engines/{crashing['id']}/log?lines=500").json()["lines"]
    assert any("restarting engine" in line for line in log)

    good_path.write_text(good_path.read_text() + "# changed\n")
    changed = api.post(url, json={"fen": FEN})
    assert changed.status_code == 409
    assert changed.json()["detail"]["type"] == "engine_binary_changed"

    assert api.post(f"/api/engines/{engine['id']}/retire").json()["status"] == "retired"
    assert api.get("/api/engines").json()[0]["id"] == crashing["id"]
    assert len(api.get("/api/engines?include_retired=true").json()) == 2
    assert api.post(url, json={"fen": FEN}).status_code == 422


def test_register_rejects_a_non_engine(api: TestClient, fake_engine: Callable[..., Path]) -> None:
    response = api.post("/api/engines", json={"path": str(fake_engine("bad_handshake"))})
    assert response.status_code == 422
    assert "UCI" in response.json()["detail"]["message"]
    assert api.post("/api/engines", json={"path": "/no/such/engine"}).status_code == 422
