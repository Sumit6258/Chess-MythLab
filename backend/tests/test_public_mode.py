# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Public mode: identity, isolation between accounts, gating, limits and redaction.

Every test runs the real application in public mode against temporary folders.
GitHub is replaced by a fake client; nothing leaves the machine.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import urllib.parse
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from app.main import create_app
from mythlab.access.deletion import DeletionError, purge_due, reapply_ledger
from mythlab.access.identity import GitHubUser, SignInError, safe_return_to
from mythlab.config import Settings
from mythlab.database import (
    DatasetRecord,
    JobRecord,
    SessionRecord,
    UploadRecord,
    UserRecord,
    session_scope,
)
from mythlab.engines.profiles import ProfileSpec, create_profile
from mythlab.engines.publishing import publish
from mythlab.engines.registry import register_engine
from mythlab.jobs import enqueue, run_worker
from mythlab.jobs.queue import claim, now
from mythlab.jobs.worker import JobContext
from mythlab.position_foundry.params import FenListParams
from mythlab.position_foundry.service import create_dataset
from mythlab.storage import init_data_dir
from tests.conftest import make_settings

ORIGIN = "https://chess.example.test"
API = "https://api.example.test"
WRITE = {"Origin": ORIGIN, "X-MythLab-Client": "web"}
FEN = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
FENS = "\n".join(
    [
        FEN,
        "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
        "8/5pk1/6p1/3R4/5P2/6PK/r7/8 b - - 0 45",
    ]
)


def public_settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "mode": "public",
        "allowed_origins": ORIGIN,
        "frontend_url": ORIGIN,
        "public_api_url": API,
        "github_client_id": "client-id",
        "github_client_secret": "client-secret",
    }
    values.update(overrides)
    return make_settings(tmp_path, **values)


class FakeGitHub:
    """Maps code ``c<id>`` to GitHub user ``<id>``; records what it was asked."""

    def __init__(self) -> None:
        self.verifiers: list[str] = []

    def exchange_code(self, code: str, verifier: str, redirect_uri: str) -> str:
        assert redirect_uri == f"{API}/api/auth/github/callback"
        if not code.startswith("c"):
            raise SignInError("GitHub did not accept the sign-in. Start again.")
        self.verifiers.append(verifier)
        return f"token-{code[1:]}"

    def fetch_user(self, access_token: str) -> GitHubUser:
        number = int(access_token.removeprefix("token-"))
        return GitHubUser(github_id=number, login=f"player{number}")


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    cfg = public_settings(tmp_path)
    init_data_dir(cfg, allow_same_device=True)
    return cfg


@pytest.fixture
def app(settings: Settings, github: FakeGitHub) -> Iterator[FastAPI]:
    application = create_app(settings)
    application.state.github_client_factory = lambda _s: github
    with TestClient(application, base_url=API):  # runs migrations once
        yield application


def client(app: FastAPI) -> TestClient:
    return TestClient(app, base_url=API)


def sign_in(app: FastAPI, github_id: int, return_to: str = "/#/foundry") -> TestClient:
    browser = client(app)
    start = browser.get(
        "/api/auth/github/start", params={"return_to": return_to}, follow_redirects=False
    )
    assert start.status_code == 303, start.text
    query = urllib.parse.parse_qs(urllib.parse.urlparse(start.headers["location"]).query)
    assert query["code_challenge_method"] == ["S256"]
    back = browser.get(
        "/api/auth/github/callback",
        params={"code": f"c{github_id}", "state": query["state"][0]},
        follow_redirects=False,
    )
    assert back.status_code == 303
    assert back.headers["location"] == ORIGIN + return_to
    return browser


def run_jobs(settings: Settings) -> None:
    run_worker(settings, once=True, log=lambda _m: None)


def fen_dataset(browser: TestClient, name: str = "mine") -> dict[str, Any]:
    res = browser.post(
        "/api/datasets",
        json={"name": name, "params": {"kind": "fen_list", "text": FENS}},
        headers=WRITE,
    )
    assert res.status_code == 201, res.text
    return res.json()


def curated(settings: Settings, app: FastAPI) -> str:
    with session_scope(app.state.session_factory) as session:
        dataset, _ = create_dataset(
            session, settings, "Curated", FenListParams(text=FENS), owner_id="public"
        )
        dataset_id = dataset.id
    run_jobs(settings)
    return dataset_id


# ------------------------------------------------------------------ configuration


def test_public_mode_refuses_incomplete_configuration(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="ALLOWED_ORIGINS"):
        make_settings(tmp_path, mode="public", frontend_url=ORIGIN, public_api_url=API)
    with pytest.raises(ValidationError, match="exact origins"):
        public_settings(tmp_path, allowed_origins="*")


def test_session_reports_mode_and_limits(app: FastAPI) -> None:
    body = client(app).get("/api/session").json()
    assert body["mode"] == "public" and body["signed_in"] is False
    assert body["limits"]["datasets"] == 0
    assert body["privacy"] == {
        "deletion_grace_days": 7,
        "backup_retention_days": 30,
        "session_days": 14,
    }


# ------------------------------------------------------------------ gating


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/system/diagnostics"),
        ("GET", "/api/system/storage"),
        ("GET", "/api/engines/candidates"),
        ("POST", "/api/engines"),
        ("POST", "/api/engines/eng_x/retire"),
        ("POST", "/api/engines/eng_x/profiles"),
        ("POST", "/api/engines/eng_x/checks"),
        ("GET", "/api/engines/eng_x/log"),
        ("GET", "/openapi.json"),
        ("GET", "/docs"),
    ],
)
def test_administrative_routes_do_not_exist(app: FastAPI, method: str, path: str) -> None:
    res = sign_in(app, 1).request(method, path, headers=WRITE, json={})
    assert res.status_code == 404


def test_about_and_health_stay_public(app: FastAPI) -> None:
    browser = client(app)
    assert browser.get("/api/health").json()["status"] == "ok"
    assert browser.get("/api/system/about").status_code == 200


# ------------------------------------------------------------------ CORS, CSRF, headers


def test_cors_allows_only_the_configured_origin(app: FastAPI) -> None:
    browser = client(app)
    ok = browser.options(
        "/api/board/state",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-mythlab-client",
        },
    )
    assert ok.headers["access-control-allow-origin"] == ORIGIN
    assert ok.headers["access-control-allow-credentials"] == "true"
    evil = browser.options(
        "/api/board/state",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in evil.headers


@pytest.mark.parametrize(
    "headers",
    [{}, {"Origin": "https://evil.example", "X-MythLab-Client": "web"}, {"Origin": ORIGIN}],
)
def test_state_changing_requests_need_origin_and_client_header(
    app: FastAPI, headers: dict[str, str]
) -> None:
    res = client(app).post(
        "/api/board/state", json={"start_fen": FEN, "moves": []}, headers=headers
    )
    assert res.status_code == 403
    assert res.json()["detail"]["type"] == "forbidden_origin"


def test_security_headers_and_board_works(app: FastAPI) -> None:
    res = client(app).post("/api/board/state", json={"start_fen": FEN, "moves": []}, headers=WRITE)
    assert res.status_code == 200
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in res.headers["content-security-policy"]


def test_oversized_bodies_are_refused(app: FastAPI) -> None:
    res = client(app).post(
        "/api/board/pgn/import",
        content=b"x" * (5 * 1024 * 1024),
        headers={**WRITE, "Content-Type": "application/json"},
    )
    assert res.status_code == 413


def test_request_rate_limit(tmp_path: Path) -> None:
    cfg = public_settings(tmp_path, rate_anonymous_per_minute=3)
    with TestClient(create_app(cfg), base_url=API) as browser:
        codes = [browser.get("/api/datasets").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


# ------------------------------------------------------------------ sign-in


def test_sign_in_creates_a_secure_session(app: FastAPI, github: FakeGitHub) -> None:
    browser = sign_in(app, 7)
    me = browser.get("/api/session").json()
    assert me["signed_in"] is True and me["user"]["login"] == "player7"
    assert len(github.verifiers[0]) >= 43  # PKCE verifier
    with session_scope(app.state.session_factory) as session:
        stored = session.scalars(select(SessionRecord)).one()
        assert stored.id_hash not in browser.cookies.values()  # only the hash is stored


def test_session_cookie_flags(app: FastAPI) -> None:
    browser = client(app)
    start = browser.get("/api/auth/github/start", follow_redirects=False)
    state = urllib.parse.parse_qs(urllib.parse.urlparse(start.headers["location"]).query)["state"][
        0
    ]
    back = browser.get(
        "/api/auth/github/callback", params={"code": "c3", "state": state}, follow_redirects=False
    )
    cookie = next(
        v for v in back.headers.get_list("set-cookie") if v.startswith("mythlab_session=")
    )
    lowered = cookie.lower()
    assert "secure" in lowered and "httponly" in lowered and "samesite=lax" in lowered


def test_state_is_single_use_and_bound_to_the_browser(app: FastAPI) -> None:
    starter = client(app)
    start = starter.get("/api/auth/github/start", follow_redirects=False)
    state = urllib.parse.parse_qs(urllib.parse.urlparse(start.headers["location"]).query)["state"][
        0
    ]
    # Another browser (no binding cookie) cannot finish this sign-in.
    other = client(app).get(
        "/api/auth/github/callback", params={"code": "c1", "state": state}, follow_redirects=False
    )
    assert other.headers["location"].endswith("signin=failed")
    # The attempt consumed the state: the right browser cannot reuse it either.
    again = starter.get(
        "/api/auth/github/callback", params={"code": "c1", "state": state}, follow_redirects=False
    )
    assert again.headers["location"].endswith("signin=failed")
    assert starter.get("/api/session").json()["signed_in"] is False


def test_return_to_never_leaves_the_frontend() -> None:
    assert safe_return_to("//evil.example/x") == "/#/explorer"
    assert safe_return_to("https://evil.example") == "/#/explorer"
    assert safe_return_to("/\\evil.example") == "/#/explorer"
    assert safe_return_to("/#/foundry") == "/#/foundry"


def test_logout_ends_the_session(app: FastAPI) -> None:
    browser = sign_in(app, 2)
    raw = browser.cookies.get("mythlab_session")
    assert browser.post("/api/auth/logout", headers=WRITE).status_code == 204
    replay = client(app)
    replay.cookies.set("mythlab_session", raw or "", domain="api.example.test")
    assert replay.get("/api/session").json()["signed_in"] is False


# ------------------------------------------------------------------ isolation


def test_anonymous_visitors_see_curated_content_only(app: FastAPI, settings: Settings) -> None:
    curated_id = curated(settings, app)
    owner = sign_in(app, 1)
    private_id = fen_dataset(owner)["dataset"]["id"]
    run_jobs(settings)
    anon = client(app)
    ids = [d["id"] for d in anon.get("/api/datasets").json()]
    assert ids == [curated_id]
    assert anon.get(f"/api/datasets/{private_id}").status_code == 404
    assert anon.get("/api/jobs").json()["jobs"] == []
    res = anon.post(
        "/api/datasets",
        json={"name": "x", "params": {"kind": "fen_list", "text": FEN}},
        headers=WRITE,
    )
    assert res.status_code == 401


def test_accounts_cannot_reach_each_other(app: FastAPI, settings: Settings) -> None:
    alice, bob = sign_in(app, 1), sign_in(app, 2)
    created = fen_dataset(alice)
    dataset_id, job_id = created["dataset"]["id"], created["job_id"]
    run_jobs(settings)
    upload = alice.post(
        "/api/uploads",
        params={"filename": "a.pgn"},
        content=b'[Event "x"]\n\n1. e4 e5 *\n',
        headers=WRITE,
    ).json()

    assert dataset_id not in [d["id"] for d in bob.get("/api/datasets").json()]
    for path in (
        f"/api/datasets/{dataset_id}",
        f"/api/datasets/{dataset_id}/stats",
        f"/api/datasets/{dataset_id}/positions",
        f"/api/datasets/{dataset_id}/export",
        f"/api/jobs/{job_id}",
    ):
        assert bob.get(path).status_code == 404, path
    for path, body in (
        (f"/api/datasets/{dataset_id}/remove", {"confirm_name": "mine"}),
        (f"/api/jobs/{job_id}/cancel", {}),
        (f"/api/jobs/{job_id}/resume", {}),
        (f"/api/uploads/{upload['id']}/remove", {}),
    ):
        assert bob.post(path, json=body, headers=WRITE).status_code == 404, path
    # Bob cannot build from Alice's upload or derive from Alice's dataset.
    stolen = bob.post(
        "/api/datasets",
        json={"name": "s", "params": {"kind": "pgn", "upload_id": upload["id"], "max_games": 1}},
        headers=WRITE,
    )
    assert stolen.status_code == 422 and "does not exist" in stolen.text
    derived = bob.post(
        "/api/datasets",
        json={"name": "d", "params": {"kind": "transform", "source_dataset_id": dataset_id}},
        headers=WRITE,
    )
    assert derived.status_code == 422 and "does not exist" in derived.text
    assert bob.get("/api/jobs").json()["jobs"] == []
    assert [u["id"] for u in bob.get("/api/uploads").json()] == []
    # Alice still sees everything of hers.
    assert alice.get(f"/api/datasets/{dataset_id}").status_code == 200
    assert alice.get(f"/api/jobs/{job_id}").status_code == 200


def test_curated_datasets_are_read_only(app: FastAPI, settings: Settings) -> None:
    curated_id = curated(settings, app)
    user = sign_in(app, 1)
    assert user.get(f"/api/datasets/{curated_id}/positions").status_code == 200
    res = user.post(
        f"/api/datasets/{curated_id}/remove", json={"confirm_name": "Curated"}, headers=WRITE
    )
    assert res.status_code == 403


# ------------------------------------------------------------------ limits


def test_dataset_limits(tmp_path: Path, github: FakeGitHub) -> None:
    cfg = public_settings(tmp_path, user_max_datasets=1, user_max_dataset_positions=100)
    init_data_dir(cfg, allow_same_device=True)
    application = create_app(cfg)
    application.state.github_client_factory = lambda _s: github
    with TestClient(application, base_url=API):
        user = sign_in(application, 1)

        def create(params: dict[str, Any]) -> Any:
            return user.post("/api/datasets", json={"name": "n", "params": params}, headers=WRITE)

        too_big = create({"kind": "random", "games": 100, "max_per_game": 2})
        assert too_big.status_code == 422 and "limit is 100" in too_big.text
        server_path = create({"kind": "pgn", "path": "/etc/passwd", "max_games": 1})
        assert server_path.status_code == 422 and "Upload" in server_path.text
        assert create({"kind": "random", "games": 10, "max_per_game": 2}).status_code == 201
        second = create({"kind": "random", "games": 10, "max_per_game": 2})
        assert second.status_code == 422 and "1 datasets per account" in second.text


def test_pgn_upload_needs_a_known_size(app: FastAPI) -> None:
    user = sign_in(app, 1)
    upload = user.post(
        "/api/uploads", params={"filename": "g.pgn"}, content=b"1. e4 e5 *\n", headers=WRITE
    ).json()
    res = user.post(
        "/api/datasets",
        json={"name": "g", "params": {"kind": "pgn", "upload_id": upload["id"]}},
        headers=WRITE,
    )
    assert res.status_code == 422 and "max games" in res.text


def test_active_job_limit(tmp_path: Path, github: FakeGitHub) -> None:
    cfg = public_settings(tmp_path, user_queued_jobs=0)
    init_data_dir(cfg, allow_same_device=True)
    application = create_app(cfg)
    application.state.github_client_factory = lambda _s: github
    with TestClient(application, base_url=API):
        user = sign_in(application, 1)
        fen_dataset(user, "one")
        res = user.post(
            "/api/datasets",
            json={"name": "two", "params": {"kind": "fen_list", "text": FEN}},
            headers=WRITE,
        )
        assert res.status_code == 429 and res.headers["retry-after"]


# ------------------------------------------------------------------ uploads


def test_upload_checks(app: FastAPI, settings: Settings) -> None:
    user = sign_in(app, 1)

    def send(name: str, data: bytes) -> Any:
        return user.post("/api/uploads", params={"filename": name}, content=data, headers=WRITE)

    assert send("x.exe", b"MZ").status_code == 422
    assert send("x.pgn.zst", b"not zstd").status_code == 422
    assert send("x.pgn", b"\x00\x01binary").status_code == 422
    assert send("x.pgn", b"").status_code == 422
    good = send("../../etc/My Games!.pgn", b"1. e4 e5 *\n")
    assert good.status_code == 201
    body = good.json()
    assert body["filename"] == "My Games_.pgn"
    with session_scope(app.state.session_factory) as session:
        record = session.get(UploadRecord, body["id"])
        assert record is not None
        assert record.relpath == f"uploads/{record.owner_id}/{record.id}.pgn"
    assert not list((settings.data_dir or Path()).rglob("*.partial"))


def test_upload_size_limit(tmp_path: Path, github: FakeGitHub) -> None:
    cfg = public_settings(tmp_path, user_upload_bytes=64 * 1024)
    init_data_dir(cfg, allow_same_device=True)
    application = create_app(cfg)
    application.state.github_client_factory = lambda _s: github
    with TestClient(application, base_url=API):
        user = sign_in(application, 1)
        res = user.post(
            "/api/uploads",
            params={"filename": "big.pgn"},
            content=b"1. e4 *\n" * 20_000,
            headers=WRITE,
        )
        assert res.status_code in {413, 422}


def test_uploaded_pgn_builds_a_dataset_without_exposing_paths(
    app: FastAPI, settings: Settings, tmp_path: Path
) -> None:
    user = sign_in(app, 1)
    pgn = sorted((Path(__file__).parent / "fixtures" / "pgn").glob("*.pgn"))
    data = pgn[0].read_bytes()
    upload = user.post(
        "/api/uploads", params={"filename": "games.pgn"}, content=data, headers=WRITE
    ).json()
    res = user.post(
        "/api/datasets",
        json={
            "name": "games",
            "params": {"kind": "pgn", "upload_id": upload["id"], "max_games": 5},
        },
        headers=WRITE,
    )
    assert res.status_code == 201, res.text
    run_jobs(settings)
    dataset_id = res.json()["dataset"]["id"]
    detail = user.get(f"/api/datasets/{dataset_id}")
    assert detail.json()["status"] == "available"
    assert "path" not in detail.json()["params"]
    assert str(tmp_path) not in detail.text
    assert str(tmp_path) not in user.get("/api/jobs").text


# ------------------------------------------------------------------ redaction


def test_failed_job_details_stay_on_the_server(app: FastAPI, settings: Settings) -> None:
    user = sign_in(app, 1)
    job_id = fen_dataset(user)["job_id"]
    with session_scope(app.state.session_factory) as session:
        job = session.get(JobRecord, job_id)
        assert job is not None
        job.status, job.status_reason = "failed", f"Traceback: File {settings.db_path} line 3"
    body = user.get(f"/api/jobs/{job_id}").json()
    assert str(settings.db_path) not in json.dumps(body)
    assert job_id in body["status_reason"]


# ------------------------------------------------------------------ engines


@pytest.fixture
def published(app: FastAPI, settings: Settings, fake_engine: Callable[..., Path]) -> dict[str, str]:
    if sys.platform == "win32":
        pytest.skip("the fake engine wrapper is a shell script")
    with session_scope(app.state.session_factory) as session:
        engine, _ = register_engine(session, settings, str(fake_engine()))
        quick = create_profile(
            session,
            settings,
            engine,
            ProfileSpec(
                name="public-quick",
                threads=1,
                hash_mb=16,
                limit_type="nodes",
                limit_value=50_000,
                multipv=1,
            ),
        )
        member = create_profile(
            session,
            settings,
            engine,
            ProfileSpec(
                name="members",
                threads=1,
                hash_mb=16,
                limit_type="nodes",
                limit_value=100_000,
                multipv=3,
            ),
        )
        hidden = create_profile(
            session,
            settings,
            engine,
            ProfileSpec(
                name="hidden",
                threads=1,
                hash_mb=16,
                limit_type="nodes",
                limit_value=60_000,
                multipv=1,
            ),
        )
        publish(session, quick.id, "anonymous", settings.analysis_anonymous_max_nodes)
        publish(session, member.id, "signed_in", settings.analysis_user_max_nodes)
        return {"engine": engine.id, "quick": quick.id, "member": member.id, "hidden": hidden.id}


def test_visitors_see_published_profiles_only(app: FastAPI, published: dict[str, str]) -> None:
    anon = client(app).get("/api/engines").json()
    assert [p["name"] for p in anon[0]["profiles"]] == ["public-quick"]
    assert "binary_path" not in anon[0]
    member = sign_in(app, 1).get(f"/api/engines/{published['engine']}").json()
    assert sorted(p["name"] for p in member["profiles"]) == ["members", "public-quick"]


def test_public_analysis_rules(app: FastAPI, published: dict[str, str]) -> None:
    anon = client(app)
    url = f"/api/engines/{published['engine']}/analyse"
    ok = anon.post(
        url, json={"fen": FEN, "profile_id": published["quick"], "multipv": 4}, headers=WRITE
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["multipv"] == 1 and "reduced" in ok.json()["notes"][0]
    nodes = anon.post(
        url, json={"fen": FEN, "profile_id": published["quick"], "nodes": 5000}, headers=WRITE
    )
    assert nodes.status_code == 422
    for profile in ("hidden", "member"):
        res = anon.post(url, json={"fen": FEN, "profile_id": published[profile]}, headers=WRITE)
        assert res.status_code == 404, profile
    assert anon.post(url, json={"fen": FEN}, headers=WRITE).status_code == 422


def test_daily_analysis_quota(
    tmp_path: Path, fake_engine: Callable[..., Path], github: FakeGitHub
) -> None:
    if sys.platform == "win32":
        pytest.skip("the fake engine wrapper is a shell script")
    cfg = public_settings(tmp_path, analysis_anonymous_per_day=2)
    init_data_dir(cfg, allow_same_device=True)
    application = create_app(cfg)
    with TestClient(application, base_url=API) as anon:
        with session_scope(application.state.session_factory) as session:
            engine, _ = register_engine(session, cfg, str(fake_engine()))
            profile = create_profile(
                session,
                cfg,
                engine,
                ProfileSpec(
                    name="q",
                    threads=1,
                    hash_mb=16,
                    limit_type="nodes",
                    limit_value=10_000,
                    multipv=1,
                ),
            )
            publish(session, profile.id, "anonymous", cfg.analysis_anonymous_max_nodes)
            ids = (engine.id, profile.id)
        url = f"/api/engines/{ids[0]}/analyse"
        codes = [
            anon.post(url, json={"fen": FEN, "profile_id": ids[1]}, headers=WRITE).status_code
            for _ in range(3)
        ]
        assert codes == [200, 200, 429]


def test_only_reproducible_node_profiles_can_be_published(
    app: FastAPI, settings: Settings, fake_engine: Callable[..., Path]
) -> None:
    from mythlab.engines.registry import EngineRegistryError

    with session_scope(app.state.session_factory) as session:
        engine, _ = register_engine(session, settings, str(fake_engine()))
        timed = create_profile(
            session,
            settings,
            engine,
            ProfileSpec(
                name="timed", threads=1, hash_mb=16, limit_type="time", limit_value=500, multipv=1
            ),
        )
        with pytest.raises(EngineRegistryError, match="reproducible"):
            publish(session, timed.id, "anonymous", 200_000)
        big = create_profile(
            session,
            settings,
            engine,
            ProfileSpec(
                name="big",
                threads=1,
                hash_mb=16,
                limit_type="nodes",
                limit_value=900_000,
                multipv=1,
            ),
        )
        with pytest.raises(EngineRegistryError, match="cap"):
            publish(session, big.id, "anonymous", 200_000)


# ------------------------------------------------------------------ deletion


def test_removed_dataset_is_deleted_after_the_grace_period(
    app: FastAPI, settings: Settings
) -> None:
    user = sign_in(app, 1)
    dataset_id = fen_dataset(user)["dataset"]["id"]
    run_jobs(settings)
    res = user.post(
        f"/api/datasets/{dataset_id}/remove", json={"confirm_name": "mine"}, headers=WRITE
    )
    assert res.json() == {"removed": dataset_id, "permanent_deletion_in_days": 7}
    assert dataset_id not in [d["id"] for d in user.get("/api/datasets").json()]
    root = settings.data_dir
    assert root is not None
    assert list((root / "trash").glob(f"{dataset_id}-*"))
    ledger = (root / "system" / "deletion-ledger.jsonl").read_text()
    assert dataset_id in ledger and "scheduled" in ledger
    with session_scope(app.state.session_factory) as session:
        assert purge_due(session, settings).purged == []
        assert purge_due(session, settings, at=now() + timedelta(days=8)).purged == [dataset_id]
        assert session.get(DatasetRecord, dataset_id) is None
    assert not list((root / "trash").glob(f"{dataset_id}-*"))


def test_local_mode_never_deletes(tmp_path: Path) -> None:
    local = make_settings(tmp_path)
    init_data_dir(local, allow_same_device=True)
    application = create_app(local)
    with (
        TestClient(application),
        session_scope(application.state.session_factory) as session,
        pytest.raises(DeletionError),
    ):
        purge_due(session, local)


def test_account_deletion_removes_everything(app: FastAPI, settings: Settings) -> None:
    user = sign_in(app, 5)
    dataset_id = fen_dataset(user)["dataset"]["id"]
    run_jobs(settings)
    user.post("/api/uploads", params={"filename": "a.pgn"}, content=b"1. e4 *\n", headers=WRITE)
    raw = user.cookies.get("mythlab_session")
    wrong = user.post("/api/account/delete", json={"confirm_login": "someone"}, headers=WRITE)
    assert wrong.status_code == 422
    res = user.post("/api/account/delete", json={"confirm_login": "player5"}, headers=WRITE)
    assert res.json()["status"] == "pending_deletion"
    replay = client(app)
    replay.cookies.set("mythlab_session", raw or "", domain="api.example.test")
    assert replay.get("/api/session").json()["signed_in"] is False  # signed out everywhere
    with session_scope(app.state.session_factory) as session:
        purge_due(session, settings, at=now() + timedelta(days=8))
        assert session.scalars(select(UserRecord)).all() == []
        assert session.get(DatasetRecord, dataset_id) is None
        assert session.scalars(select(UploadRecord)).all() == []
    root = settings.data_dir
    assert root is not None
    assert not (root / "datasets" / dataset_id).exists()
    assert not any((root / "uploads").rglob("*.pgn"))


def test_signing_in_again_allows_cancelling_deletion(app: FastAPI) -> None:
    user = sign_in(app, 6)
    user.post("/api/account/delete", json={"confirm_login": "player6"}, headers=WRITE)
    again = sign_in(app, 6)
    assert again.get("/api/session").json()["user"]["status"] == "pending_deletion"
    assert (
        again.post("/api/account/cancel-deletion", headers=WRITE).json()["user"]["status"]
        == "active"
    )


def test_restored_backup_cannot_resurrect_deleted_data(app: FastAPI, settings: Settings) -> None:
    """A database snapshot taken before a deletion is restored; the ledger wins."""
    gone, pending = sign_in(app, 8), sign_in(app, 9)
    dataset_id = fen_dataset(gone, "old")["dataset"]["id"]
    run_jobs(settings)
    snapshot = settings.db_path.with_suffix(".snapshot")
    _sqlite_copy(settings.db_path, snapshot)  # the daily backup

    gone.post("/api/account/delete", json={"confirm_login": "player8"}, headers=WRITE)
    pending.post("/api/account/delete", json={"confirm_login": "player9"}, headers=WRITE)
    with session_scope(app.state.session_factory) as session:
        purge = now() + timedelta(days=8)
        session.execute(
            UserRecord.__table__.update()
            .where(UserRecord.login == "player9")
            .values(deletion_requested_at=now())
        )
        # Only player8's grace period has passed in this scenario.
        from mythlab.database import DeletionLedgerRecord

        for entry in session.scalars(select(DeletionLedgerRecord)):
            user = session.get(UserRecord, entry.object_id)
            if user is not None and user.login == "player9":
                entry.purge_after = purge + timedelta(days=30)
        purge_due(session, settings, at=purge)

    # Disaster: restore the old snapshot, from before both deletions.
    app.state.session_factory.kw["bind"].dispose()
    _sqlite_copy(snapshot, settings.db_path)
    with session_scope(app.state.session_factory) as session:
        assert {u.login for u in session.scalars(select(UserRecord))} == {"player8", "player9"}
        report = reapply_ledger(session, settings)
        assert report.added == 2
        users = {u.login: u for u in session.scalars(select(UserRecord))}
        assert "player8" not in users  # deleted again
        assert users["player9"].status == "pending_deletion"  # hidden again until its date
        assert session.get(DatasetRecord, dataset_id) is None
        assert (
            session.scalars(
                select(SessionRecord).where(SessionRecord.user_id == users["player9"].id)
            ).all()
            == []
        )


def _sqlite_copy(source: Path, target: Path) -> None:
    """Copy a live SQLite database the safe way (the backup API), WAL included."""
    src, dst = sqlite3.connect(source), sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()


# ------------------------------------------------------------------ worker


def test_fair_claiming_alternates_between_owners(settings: Settings, app: FastAPI) -> None:
    factory = app.state.session_factory
    with session_scope(factory) as session:
        a1 = enqueue(session, "noop", {}, owner_id="usr_a").id
        a2 = enqueue(session, "noop", {}, owner_id="usr_a").id
        a3 = enqueue(session, "noop", {}, owner_id="usr_a").id
        b1 = enqueue(session, "noop", {}, owner_id="usr_b").id
    order = []
    for _ in range(4):
        with factory() as session:
            job = claim(session)
            assert job is not None
            order.append(job.id)
            job.status = "completed"
            session.commit()
    assert order == [a1, b1, a2, a3]


def test_visitor_jobs_have_a_time_limit() -> None:
    ctx = JobContext(factory=None, job_id="job_x", max_seconds=0.0)  # type: ignore[arg-type]
    assert ctx.stop_reason() is not None and "maximum run time" in (ctx.stop_reason() or "")
    assert JobContext(factory=None, job_id="job_y").stop_reason() is None  # type: ignore[arg-type]


# ------------------------------------------------------------------ readiness


def test_readiness_reports_checks_without_details(app: FastAPI) -> None:
    res = client(app).get("/api/ready")
    assert res.status_code == 503  # no worker, no engine in this test
    assert set(res.json()["checks"]) == {"database", "disk", "engine", "storage", "worker"}
    assert res.json()["checks"]["database"] is True


# ------------------------------------------------------------------ local mode and administration


def test_local_mode_session_and_uploads(tmp_path: Path) -> None:
    local = make_settings(tmp_path)
    init_data_dir(local, allow_same_device=True)
    with TestClient(create_app(local)) as api:
        assert api.get("/api/session").json()["mode"] == "local"
        upload = api.post("/api/uploads", params={"filename": "a.pgn"}, content=b"1. e4 *\n").json()
        removed = api.post(f"/api/uploads/{upload['id']}/remove").json()
        assert Path(removed["moved_to"]).is_file()  # local mode moves to trash, never deletes
        assert "trash" in removed["moved_to"]


def test_admin_bootstrap_is_idempotent(tmp_path: Path, fake_engine: Callable[..., Path]) -> None:
    if sys.platform == "win32":
        pytest.skip("the fake engine wrapper is a shell script")
    from mythlab.cli import main
    from mythlab.engines.publishing import published_list

    cfg = public_settings(tmp_path, stockfish_path=fake_engine())
    init_data_dir(cfg, allow_same_device=True)
    assert main(["admin", "bootstrap"], cfg) == 0
    assert main(["admin", "bootstrap"], cfg) == 0
    application = create_app(cfg)
    with (
        TestClient(application, base_url=API),
        session_scope(application.state.session_factory) as session,
    ):
        tiers = sorted((r.min_tier, p.name) for r, p in published_list(session))
    assert tiers == [("anonymous", "public-quick"), ("signed_in", "public-standard")]


def test_curated_pgn_datasets_need_provenance(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from mythlab.cli import main

    cfg = public_settings(tmp_path)
    init_data_dir(cfg, allow_same_device=True)
    pgn = str(sorted((Path(__file__).parent / "fixtures" / "pgn").glob("*.pgn"))[0])
    assert main(["foundry", "pgn", pgn, "--name", "Sample"], cfg) == 1
    assert "--source-name" in capsys.readouterr().err
    code = main(
        [
            "foundry",
            "pgn",
            pgn,
            "--name",
            "Sample",
            "--max-games",
            "5",
            "--source-name",
            "Lichess open database",
            "--licence",
            "CC0-1.0",
            "--source-url",
            "https://database.lichess.org/",
            "--source-date",
            "2026-11",
            "--processing",
            "first 5 games",
        ],
        cfg,
    )
    assert code == 0
    application = create_app(cfg)
    with TestClient(application, base_url=API) as anon:
        listed = anon.get("/api/datasets").json()
        assert listed[0]["owner"] == "public"
        assert listed[0]["provenance"]["licence"] == "CC0-1.0"
    root = cfg.data_dir
    assert root is not None
    stored = json.loads((root / "datasets" / listed[0]["id"] / "provenance.json").read_text())
    assert stored["source_name"] == "Lichess open database"


def test_public_server_restarts_a_dead_worker(tmp_path: Path) -> None:
    import time

    from mythlab.cli import _WorkerSupervisor

    marker = tmp_path / "runs.txt"
    script = f"open({str(marker)!r}, 'a').write('x'); raise SystemExit(3)"
    supervisor = _WorkerSupervisor([sys.executable, "-c", script], restart=True)
    supervisor.start()
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and (not marker.exists() or len(marker.read_text()) < 2):
        time.sleep(0.1)
    supervisor.stop()
    assert len(marker.read_text()) >= 2  # started, died, restarted


def test_signout_all_ends_every_session(app: FastAPI, settings: Settings) -> None:
    from mythlab.cli import main

    browser = sign_in(app, 11)
    assert browser.get("/api/session").json()["signed_in"] is True
    assert main(["users", "signout-all"], settings) == 0
    assert browser.get("/api/session").json()["signed_in"] is False


def test_untrusted_pgn_reading_is_bounded(tmp_path: Path) -> None:
    from mythlab.position_foundry.sources import (
        ReadLimits,
        SourceError,
        describe_source,
        iter_source_games,
    )

    good = sorted((Path(__file__).parent / "fixtures" / "pgn").glob("*.pgn"))[0]
    limits = ReadLimits(max_line_bytes=64 * 1024)
    assert len(list(iter_source_games(describe_source(good), limits))) > 0
    hostile = tmp_path / "hostile.pgn"
    hostile.write_bytes(b'[Event "x"]\n{' + b"a" * (200 * 1024) + b"}\n1. e4 *\n")
    with pytest.raises(SourceError, match="longer than 64 KiB"):
        list(iter_source_games(describe_source(hostile), limits))
    # Trusted local files keep the earlier behaviour.
    assert len(list(iter_source_games(describe_source(hostile)))) == 1


def test_error_messages_never_show_server_paths(app: FastAPI, settings: Settings) -> None:
    user = sign_in(app, 12)
    dataset_id = fen_dataset(user)["dataset"]["id"]
    run_jobs(settings)
    root = settings.data_dir
    assert root is not None
    shutil.rmtree(root / "datasets" / dataset_id)  # the folder vanishes behind the API's back
    res = user.get(f"/api/datasets/{dataset_id}/stats")
    assert res.status_code == 422
    assert str(root) not in res.text
