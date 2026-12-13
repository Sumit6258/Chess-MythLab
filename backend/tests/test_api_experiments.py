# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Phase 4 over HTTP and the command line: builder flow, lock jobs, isolation and limits."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import create_app
from mythlab.access.deletion import purge_due
from mythlab.cli import main as cli_main
from mythlab.config import Settings
from mythlab.database import session_scope
from mythlab.database.models import ExperimentPositionRecord, ExperimentRecord, JobRecord
from mythlab.engines.publishing import publish
from mythlab.jobs import run_worker
from mythlab.jobs.queue import claim, now
from mythlab.jobs.worker import StopSignal, execute_job
from mythlab.storage import init_data_dir
from tests.compiler_fixtures import bishop_pair_fens, build_fen_dataset, reproducible_profile
from tests.conftest import make_settings
from tests.test_public_mode import WRITE, FakeGitHub, public_settings, sign_in

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake engine wrapper is a shell script"
)

LOOSE = {"openness": "any", "phase": "any", "quiet": False, "eval_window_cp": "none"}


def create_body(dataset: str, profile: str, **kw: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "template_id": "minor_piece_pair_substitution",
        "parameters": LOOSE,
        "question": "Is the bishop pair better than two knights?",
        "datasets": [dataset],
        "origins": ["imported_fen"],
        "engine_profile_id": profile,
        "n_units": 30,
        "seed": 5,
    }
    body.update(kw)
    return body


def work(settings: Settings) -> None:
    run_worker(settings, once=True, log=lambda _m: None)


# ------------------------------------------------------------------ local mode


@pytest.fixture
def local(tmp_path: Path, fake_engine: Callable[..., Path]) -> Iterator[dict[str, Any]]:
    settings = make_settings(tmp_path, stockfish_path=fake_engine())
    init_data_dir(settings, allow_same_device=True)
    app = create_app(settings)
    with TestClient(app) as api:
        factory = app.state.session_factory
        yield {
            "api": api,
            "settings": settings,
            "factory": factory,
            "dataset": build_fen_dataset(factory, settings, bishop_pair_fens(300)),
            "profile": reproducible_profile(factory, settings, fake_engine()),
        }


def test_read_only_compiler_routes(local: dict[str, Any]) -> None:
    api = local["api"]
    templates = api.get("/api/templates").json()
    assert {t["id"] for t in templates} == {
        "minor_piece_pair_substitution",
        "knight_rim_relocation",
    }
    one = api.get("/api/templates/knight_rim_relocation/1").json()
    assert one["compare"] == ["RIM", "CENTRE"]
    assert api.get("/api/templates/knight_rim_relocation/9").status_code == 404
    vocab = api.get("/api/vocabulary").json()
    assert vocab["entries"] and "ignore" in vocab
    evaluators = api.get("/api/compiler/evaluators").json()
    assert [(e["profile_id"], e["usable"]) for e in evaluators if e["name"] == "lab"] == [
        (local["profile"], True)
    ]
    assert any(e["name"] == "default" and not e["usable"] for e in evaluators)
    parsed = api.post("/api/compiler/parse", json={"text": "Is a knight on the rim dim?"}).json()
    assert parsed["template"] == "knight_rim_relocation"
    assert api.post("/api/compiler/parse", json={"text": "x", "extra": 1}).status_code == 422


def test_builder_flow_from_draft_to_verified_lock(local: dict[str, Any]) -> None:
    api, settings = local["api"], local["settings"]
    res = api.post("/api/experiments", json=create_body(local["dataset"], local["profile"]))
    assert res.status_code == 201, res.text
    exp = res.json()["experiment"]
    eid = exp["id"]
    assert (eid, exp["status"]) == ("MYTH-0001.v1", "draft")

    count = api.get(f"/api/experiments/{eid}/count").json()
    assert count["eligible"] == 300
    preview = api.get(f"/api/experiments/{eid}/preview", params={"n": 3}).json()
    assert len(preview["units"]) == 3
    assert set(preview["units"][0]["arms"]) == {"BB", "BN", "NN"}
    assert api.get(f"/api/experiments/{eid}/preview", params={"n": 99}).status_code == 422

    spec = exp["spec"]
    spec["decision"]["rope"] = [-0.03, 0.03]
    updated = api.put(f"/api/experiments/{eid}", json={"spec": spec})
    assert updated.status_code == 200, updated.text
    assert updated.json()["spec"]["decision"]["rope"] == [-0.03, 0.03]
    bad = dict(spec, unknown_variable=1)
    assert api.put(f"/api/experiments/{eid}", json={"spec": bad}).status_code == 422

    wrong = api.post(f"/api/experiments/{eid}/lock", json={"confirm_id": "MYTH-0002.v1"})
    assert wrong.status_code == 422
    lock = api.post(f"/api/experiments/{eid}/lock", json={"confirm_id": eid})
    assert lock.status_code == 202
    again = api.post(f"/api/experiments/{eid}/lock", json={"confirm_id": eid})
    assert again.status_code == 422 and "already has a job" in again.json()["detail"]["message"]
    work(settings)
    job = api.get(f"/api/jobs/{lock.json()['job_id']}").json()
    assert job["status"] == "completed"
    assert job["result"]["locked"] is True and job["result"]["unit_count"] == 30

    detail = api.get(f"/api/experiments/{eid}").json()
    assert detail["status"] == "locked" and detail["lock_report"]["units_drawn"] == 30
    blocked = api.put(f"/api/experiments/{eid}", json={"spec": spec})
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["type"] == "experiment_locked"

    page = api.get(f"/api/experiments/{eid}/positions", params={"limit": 50}).json()
    rest = api.get(
        f"/api/experiments/{eid}/positions", params={"after": page["next_after"], "limit": 200}
    ).json()
    assert len(page["rows"]) + len(rest["rows"]) == 90 and rest["next_after"] is None
    download = api.get(f"/api/experiments/{eid}/spec")
    assert download.headers["content-disposition"] == f'attachment; filename="{eid}.spec.json"'
    assert json.loads(download.text)["decision"]["rope"] == [-0.03, 0.03]

    verify = api.post(f"/api/experiments/{eid}/verify")
    assert verify.status_code == 202
    work(settings)
    report = api.get(f"/api/jobs/{verify.json()['job_id']}").json()["result"]
    assert report["verified"] is True

    v2 = api.post(f"/api/experiments/{eid}/versions")
    assert v2.status_code == 201 and v2.json()["experiment"]["parent_version_id"] == eid
    history = api.get(f"/api/experiments/{eid}/history").json()
    assert [h["id"] for h in history] == ["MYTH-0001.v1", "MYTH-0001.v2"]
    assert api.post(f"/api/experiments/{eid}/remove", json={"confirm_id": eid}).status_code == 409
    removed = api.post("/api/experiments/MYTH-0001.v2/remove", json={"confirm_id": "MYTH-0001.v2"})
    assert removed.status_code == 200
    assert [e["id"] for e in api.get("/api/experiments").json()] == [eid]


def test_lock_with_too_few_units_completes_with_an_explanation(local: dict[str, Any]) -> None:
    api = local["api"]
    eid = api.post(
        "/api/experiments", json=create_body(local["dataset"], local["profile"], n_units=20_000)
    ).json()["experiment"]["id"]
    job_id = api.post(f"/api/experiments/{eid}/lock", json={"confirm_id": eid}).json()["job_id"]
    work(local["settings"])
    job = api.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "completed"
    assert job["result"]["locked"] is False and "valid units" in job["result"]["message"]
    assert api.get(f"/api/experiments/{eid}").json()["status"] == "draft"


def test_interrupted_lock_leaves_the_draft_unchanged_and_resumes(local: dict[str, Any]) -> None:
    api, settings, factory = local["api"], local["settings"], local["factory"]
    eid = api.post("/api/experiments", json=create_body(local["dataset"], local["profile"])).json()[
        "experiment"
    ]["id"]
    job_id = api.post(f"/api/experiments/{eid}/lock", json={"confirm_id": eid}).json()["job_id"]
    with session_scope(factory) as session:
        assert claim(session, job_id) is not None
    stop = StopSignal()
    stop.set("test shutdown")
    assert execute_job(factory, settings, job_id, stop) == "interrupted"
    with session_scope(factory) as session:
        record = session.get(ExperimentRecord, eid)
        assert record is not None and record.status == "draft"
        assert session.scalars(select(ExperimentPositionRecord)).all() == []
    assert api.post(f"/api/jobs/{job_id}/resume").status_code == 200
    work(settings)
    assert api.get(f"/api/experiments/{eid}").json()["status"] == "locked"


def test_draft_changed_after_the_lock_request(local: dict[str, Any]) -> None:
    api = local["api"]
    exp = api.post("/api/experiments", json=create_body(local["dataset"], local["profile"])).json()[
        "experiment"
    ]
    eid = exp["id"]
    job_id = api.post(f"/api/experiments/{eid}/lock", json={"confirm_id": eid}).json()["job_id"]
    spec = exp["spec"]
    spec["sample"]["seed"] = 77
    assert api.put(f"/api/experiments/{eid}", json={"spec": spec}).status_code == 200
    work(local["settings"])
    result = api.get(f"/api/jobs/{job_id}").json()["result"]
    assert result["locked"] is False and "changed" in result["message"]
    assert api.get(f"/api/experiments/{eid}").json()["status"] == "draft"


def test_unknown_inputs_are_rejected(local: dict[str, Any]) -> None:
    api = local["api"]
    body = create_body(local["dataset"], local["profile"])
    for change, status in (
        ({"parameters": {"colour": "white"}}, 422),
        ({"template_id": "rook_on_seventh"}, 422),
        ({"datasets": ["ds_missing"]}, 422),
        ({"engine_profile_id": "prof_missing"}, 201),  # checked when locking
        ({"surprise": True}, 422),
    ):
        assert api.post("/api/experiments", json={**body, **change}).status_code == status
    eid = "MYTH-0001.v1"
    res = api.post(f"/api/experiments/{eid}/lock", json={"confirm_id": eid})
    assert res.status_code == 422 and "does not exist" in res.json()["detail"]["message"]
    assert api.get("/api/experiments/MYTH-9999.v1").status_code == 404


def test_cli_lifecycle(
    local: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = local["settings"]

    def run(*args: str) -> int:
        return cli_main(list(args), settings=settings)

    assert run("experiment", "templates") == 0
    assert run("experiment", "parse", "Is a rook on the seventh rank strong?") == 1
    capsys.readouterr()
    code = run(
        "experiment", "create", "--template", "minor_piece_pair_substitution",
        "--question", "Bishop pair?", "--dataset", local["dataset"], "--origin", "imported_fen",
        "--profile", local["profile"], "--units", "25", "--seed", "8",
        "--param", "openness=any", "--param", "phase=any", "--param", "quiet=false",
        "--param", "eval_window_cp=none",
    )  # fmt: skip
    assert code == 0
    eid = "MYTH-0001.v1"
    assert run("experiment", "count", eid) == 0
    assert run("experiment", "preview", eid, "-n", "2") == 0
    assert run("experiment", "lock", eid) == 1  # needs the typed ID
    assert run("experiment", "lock", eid, "--yes", eid) == 0
    assert "Locked MYTH-0001.v1: 25 units" in capsys.readouterr().out
    assert run("experiment", "verify", eid) == 0
    out = tmp_path / "export.json"
    assert run("experiment", "export", eid, "--output", str(out)) == 0
    exported = json.loads(out.read_text())
    assert len(exported["positions"]) == 75 and exported["status"] == "locked"
    assert run("experiment", "new-version", eid) == 0
    assert run("experiment", "history", eid) == 0
    assert "MYTH-0001.v2" in capsys.readouterr().out
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps({**exported["spec"], "hypothesis_id": "MYTH-0001", "x": 1}))
    assert run("experiment", "edit", "MYTH-0001.v2", "--spec-file", str(spec_file)) == 1
    assert run("experiment", "edit", eid, "--spec-file", str(spec_file)) == 1
    assert run("experiment", "remove", "MYTH-0001.v2", "--yes", "MYTH-0001.v2") == 0
    assert run("experiment", "list") == 0


# ------------------------------------------------------------------ public mode


@pytest.fixture
def public(tmp_path: Path, fake_engine: Callable[..., Path]) -> Iterator[dict[str, Any]]:
    settings = public_settings(tmp_path, user_max_experiments=2, user_max_experiment_units=50)
    init_data_dir(settings, allow_same_device=True)
    app = create_app(settings)
    app.state.github_client_factory = lambda _s: FakeGitHub()
    with TestClient(app, base_url="https://api.example.test"):
        factory = app.state.session_factory
        profile = reproducible_profile(factory, settings, fake_engine())
        with session_scope(factory) as session:
            publish(session, profile, "signed_in", settings.analysis_user_max_nodes)
        yield {
            "app": app,
            "settings": settings,
            "factory": factory,
            "profile": profile,
            "curated": build_fen_dataset(factory, settings, bishop_pair_fens(300), owner="public"),
        }


def test_public_visitors_and_isolation(public: dict[str, Any]) -> None:
    app: FastAPI = public["app"]
    anonymous = TestClient(app, base_url="https://api.example.test")
    assert anonymous.get("/api/templates").status_code == 200
    assert anonymous.get("/api/experiments").json() == []
    body = create_body(public["curated"], public["profile"])
    assert anonymous.post("/api/experiments", json=body, headers=WRITE).status_code == 401

    assert anonymous.get("/api/compiler/evaluators").json() == []  # published for members only
    alice, bob = sign_in(app, 11), sign_in(app, 12)
    assert [e["usable"] for e in alice.get("/api/compiler/evaluators").json()] == [True]
    res = alice.post("/api/experiments", json=body, headers=WRITE)
    assert res.status_code == 201, res.text
    eid = res.json()["experiment"]["id"]
    assert alice.get(f"/api/experiments/{eid}/count").status_code == 200
    assert anonymous.get(f"/api/experiments/{eid}/count").status_code == 401
    for path in (f"/api/experiments/{eid}", f"/api/experiments/{eid}/spec"):
        assert bob.get(path).status_code == 404
        assert anonymous.get(path).status_code == 404
    assert bob.get("/api/experiments").json() == []
    lock = bob.post(f"/api/experiments/{eid}/lock", json={"confirm_id": eid}, headers=WRITE)
    assert lock.status_code == 404

    lock = alice.post(f"/api/experiments/{eid}/lock", json={"confirm_id": eid}, headers=WRITE)
    assert lock.status_code == 202, lock.text
    work(public["settings"])
    assert alice.get(f"/api/jobs/{lock.json()['job_id']}").json()["result"]["locked"] is True
    assert bob.get(f"/api/jobs/{lock.json()['job_id']}").status_code == 404


def test_public_limits_and_unpublished_profiles(public: dict[str, Any]) -> None:
    app: FastAPI = public["app"]
    user = sign_in(app, 21)
    body = create_body(public["curated"], public["profile"])
    too_big = user.post("/api/experiments", json={**body, "n_units": 51}, headers=WRITE)
    assert too_big.status_code == 422 and "50" in too_big.json()["detail"]["message"]
    first = user.post("/api/experiments", json=body, headers=WRITE).json()["experiment"]
    user.post("/api/experiments", json=body, headers=WRITE)
    third = user.post("/api/experiments", json=body, headers=WRITE)
    assert third.status_code == 422 and "limit is 2" in third.json()["detail"]["message"]
    spec = first["spec"]
    spec["sample"]["n_units"] = 500
    spec["decision"]["min_units"] = 30
    assert (
        user.put(f"/api/experiments/{first['id']}", json={"spec": spec}, headers=WRITE).status_code
        == 422
    )

    hidden = reproducible_profile(
        public["factory"], public["settings"], public["settings"].stockfish_path, name="hidden"
    )
    draft = user.post(
        f"/api/experiments/{first['id']}/remove", json={"confirm_id": first["id"]}, headers=WRITE
    )
    assert draft.status_code == 200
    with_hidden = user.post(
        "/api/experiments", json={**body, "engine_profile_id": hidden}, headers=WRITE
    ).json()["experiment"]
    res = user.post(
        f"/api/experiments/{with_hidden['id']}/lock",
        json={"confirm_id": with_hidden["id"]},
        headers=WRITE,
    )
    assert res.status_code == 422 and "does not exist" in res.json()["detail"]["message"]


def test_account_deletion_removes_experiments(public: dict[str, Any]) -> None:
    app: FastAPI = public["app"]
    user = sign_in(app, 31)
    eid = user.post(
        "/api/experiments", json=create_body(public["curated"], public["profile"]), headers=WRITE
    ).json()["experiment"]["id"]
    user.post(f"/api/experiments/{eid}/lock", json={"confirm_id": eid}, headers=WRITE)
    work(public["settings"])
    user.post("/api/account/delete", json={"confirm_login": "player31"}, headers=WRITE)
    with session_scope(public["factory"]) as session:
        purge_due(session, public["settings"], at=now() + timedelta(days=8))
    with session_scope(public["factory"]) as session:
        assert session.scalars(select(ExperimentRecord)).all() == []
        assert session.scalars(select(ExperimentPositionRecord)).all() == []
        assert session.scalars(select(JobRecord).where(JobRecord.owner_id != "public")).all() == []
