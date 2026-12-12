# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""HTTP API for datasets and jobs."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from mythlab.config import Settings
from mythlab.jobs import run_worker
from mythlab.storage import init_data_dir
from tests.conftest import make_settings

RANDOM = {
    "kind": "random",
    "games": 60,
    "min_plies": 6,
    "max_plies": 40,
    "max_per_game": 3,
    "seed": 2,
}


@pytest.fixture
def ready(tmp_path: Path) -> Settings:
    settings = make_settings(tmp_path)
    init_data_dir(settings, allow_same_device=True)
    return settings


@pytest.fixture
def api(ready: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(ready)) as client:
        yield client


def build(
    api: TestClient, ready: Settings, params: dict[str, object] = RANDOM, name: str = "API test"
) -> str:
    res = api.post("/api/datasets", json={"name": name, "params": params})
    assert res.status_code == 201, res.text
    run_worker(ready, once=True, log=lambda _m: None)
    return str(res.json()["dataset"]["id"])


def test_create_generate_browse(api: TestClient, ready: Settings) -> None:
    dataset_id = build(api, ready)
    detail = api.get(f"/api/datasets/{dataset_id}").json()
    assert (detail["status"], detail["available"]) == ("available", True)
    assert detail["manifest"]["rows"] == detail["row_count"]

    first = api.get(f"/api/datasets/{dataset_id}/positions", params={"limit": 10}).json()
    second = api.get(
        f"/api/datasets/{dataset_id}/positions", params={"limit": 10, "after": first["next_after"]}
    ).json()
    assert len(first["rows"]) == 10
    assert {r["position_id"] for r in first["rows"]}.isdisjoint(
        r["position_id"] for r in second["rows"]
    )

    filtered = api.get(
        f"/api/datasets/{dataset_id}/positions",
        params={"quiet_only": "true", "side_to_move": "w", "limit": 200},
    ).json()
    assert all(r["is_quiet"] and r["side_to_move"] == "w" for r in filtered["rows"])

    pid = first["rows"][0]["position_id"]
    assert (
        api.get(f"/api/datasets/{dataset_id}/positions/{pid}").json()["fen"]
        == first["rows"][0]["fen"]
    )
    assert api.get(f"/api/datasets/{dataset_id}/positions/pos_0000000000000000").status_code == 404


def test_stats_and_export(api: TestClient, ready: Settings) -> None:
    dataset_id = build(api, ready)
    stats = api.get(f"/api/datasets/{dataset_id}/stats").json()
    assert stats["rows"] > 0 and len(stats["histograms"]["phase"]) == 10
    res = api.get(
        f"/api/datasets/{dataset_id}/export",
        params={"format": "fen", "limit": 7, "quiet_only": "true"},
    )
    assert res.status_code == 200
    assert "attachment" in res.headers["content-disposition"]
    assert len(res.text.splitlines()) == 7
    csv_res = api.get(f"/api/datasets/{dataset_id}/export", params={"format": "csv", "limit": 3})
    assert csv_res.text.splitlines()[0].startswith("position_id,fen")


def test_filter_validation(api: TestClient, ready: Settings) -> None:
    dataset_id = build(api, ready)
    bad = api.get(
        f"/api/datasets/{dataset_id}/positions", params={"phase_min": 0.9, "phase_max": 0.1}
    )
    assert bad.status_code == 422
    assert (
        api.get(
            f"/api/datasets/{dataset_id}/positions", params={"bishop_pair": "sometimes"}
        ).status_code
        == 422
    )
    typo = api.get(f"/api/datasets/{dataset_id}/positions", params={"quite_only": "true"})
    assert typo.status_code == 422 and "quite_only" in typo.json()["detail"]["message"]


def test_transform_through_the_api(api: TestClient, ready: Settings) -> None:
    source = build(api, ready)
    derived = build(
        api,
        ready,
        {"kind": "transform", "source_dataset_id": source, "transform": "colour_swap"},
        "swapped",
    )
    body = api.get(f"/api/datasets/{derived}").json()
    assert body["parent_dataset_id"] == source
    assert body["row_count"] == api.get(f"/api/datasets/{source}").json()["row_count"]


def test_remove_requires_the_exact_name(api: TestClient, ready: Settings) -> None:
    dataset_id = build(api, ready, name="Keep me safe")
    wrong = api.post(f"/api/datasets/{dataset_id}/remove", json={"confirm_name": "keep me safe"})
    assert wrong.status_code == 422
    ok = api.post(f"/api/datasets/{dataset_id}/remove", json={"confirm_name": "Keep me safe"})
    assert ok.status_code == 200 and "trash" in ok.json()["moved_to"]
    assert all(d["id"] != dataset_id for d in api.get("/api/datasets").json())


def test_jobs_endpoints(api: TestClient, ready: Settings) -> None:
    build(api, ready)
    body = api.get("/api/jobs").json()
    assert body["worker"]["alive"] is False
    job = body["jobs"][0]
    assert (job["status"], job["progress_percent"], job["progress_unit"]) == (
        "completed",
        100.0,
        "games",
    )
    assert api.get(f"/api/jobs/{job['id']}").json()["result"]["rows"] > 0
    conflict = api.post(f"/api/jobs/{job['id']}/cancel")
    assert conflict.status_code == 409 and conflict.json()["detail"]["type"] == "job_state_error"
    assert api.get("/api/jobs/job_missing").status_code == 404


def test_request_validation(api: TestClient) -> None:
    assert (
        api.post(
            "/api/datasets", json={"name": "x", "params": {"kind": "random", "games": 0}}
        ).status_code
        == 422
    )
    missing = api.post(
        "/api/datasets", json={"name": "x", "params": {"kind": "pgn", "path": "/no/such.pgn"}}
    )
    assert missing.status_code == 422 and missing.json()["detail"]["type"] == "dataset_error"
    unknown = api.post(
        "/api/datasets", json={"name": "x", "params": {"kind": "random", "colour": "blue"}}
    )
    assert unknown.status_code == 422  # extra fields are rejected, not ignored
    assert api.get("/api/datasets/ds_missing").status_code == 404


def test_disconnected_drive_is_reported(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, data_dir=tmp_path / "unplugged")
    with TestClient(create_app(settings)) as client:
        res = client.post("/api/datasets", json={"name": "x", "params": RANDOM})
        assert res.status_code == 409
        assert res.json()["detail"]["state"] == "missing"
