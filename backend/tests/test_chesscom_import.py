# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""The Chess.com import job end to end, against a fake PubAPI (no network)."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

import mythlab.sources.chesscom as chesscom
import mythlab.sources.jobs as import_jobs
from mythlab.database import make_engine, make_session_factory, session_scope, upgrade_database
from mythlab.database.models import DatasetRecord, JobRecord, UploadRecord
from mythlab.jobs import run_job_now
from mythlab.jobs.queue import enqueue, request_cancel, request_resume
from mythlab.position_foundry.params import PgnParams
from mythlab.position_foundry.service import create_dataset
from mythlab.position_foundry.uploads import upload_path, upload_source
from mythlab.sources.chesscom import HttpResponse
from mythlab.sources.provenance import CHESSCOM_LICENCE
from mythlab.storage import init_data_dir
from tests.conftest import make_settings

MOVES = (
    "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6 "
    "8. c3 O-O 9. h3 Nb8 10. d4 Nbd7 11. c4 c6 12. cxb5 axb5 13. Nc3 Bb7 "
    "14. Bg5 b4 15. Nb1 h6 16. Bh4 c5 17. dxe5 Nxe4 18. Bxe7 Qxe7 19. exd6 Qf6 "
    "20. Nbd2 Nxd6 21. Nc4 Nxc4 22. Bxc4 Nb6 23. Ne5 Rae8 1-0"
)


def game(
    n: int, *, time_class: str = "blitz", rated: bool = True, rules: str = "chess"
) -> dict[str, Any]:
    pgn = (
        f'[Event "Live Chess"]\n[Site "Chess.com"]\n[Link "https://www.chess.com/game/live/{n}"]\n'
    )
    pgn += f'[White "alpha"]\n[Black "beta"]\n[Result "1-0"]\n\n{MOVES}\n'
    return {
        "url": f"https://www.chess.com/game/live/{n}",
        "pgn": pgn,
        "rules": rules,
        "time_class": time_class,
        "rated": rated,
        "end_time": 1_700_000_000 + n,
    }


MONTHS: dict[str, list[dict[str, Any]]] = {
    "2026/01": [game(1), game(2, time_class="rapid"), game(3, rules="chess960")],
    "2026/02": [game(4), game(5, rated=False), game(6, time_class="bullet")],
    "2026/03": [game(7), game(8)],
}


class FakePubApi:
    def __init__(self) -> None:
        self.requests: Counter[str] = Counter()
        self.on_request: Any = None

    def __call__(
        self, url: str, headers: dict[str, str], timeout: float, max_bytes: int
    ) -> HttpResponse:
        assert url.startswith("https://api.chess.com/pub/player/")
        assert "ChessMythLab/" in headers["User-Agent"]
        self.requests[url] += 1
        if self.on_request:
            self.on_request(url)
        if url.endswith("/games/archives"):
            body = {
                "archives": [f"https://api.chess.com/pub/player/alpha/games/{m}" for m in MONTHS]
            }
            return HttpResponse(200, {"etag": '"a1"'}, json.dumps(body).encode())
        match = re.search(r"/games/(\d{4}/\d{2})$", url)
        if match and match.group(1) in MONTHS:
            return HttpResponse(200, {}, json.dumps({"games": MONTHS[match.group(1)]}).encode())
        return HttpResponse(404, {}, b"")


@pytest.fixture
def lab(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    settings = make_settings(tmp_path, chesscom_contact="owner@example.org")
    init_data_dir(settings, allow_same_device=True)
    upgrade_database(settings)
    api = FakePubApi()
    monkeypatch.setattr(chesscom, "urllib_transport", api)
    monkeypatch.setattr(import_jobs, "REQUEST_INTERVAL", 0.0)
    return {
        "settings": settings,
        "factory": make_session_factory(make_engine(settings)),
        "api": api,
    }


def start(lab: dict[str, Any], **payload: Any) -> str:
    body = {"username": "Alpha", "first_month": "2026-01", "last_month": "2026-03", **payload}
    with session_scope(lab["factory"]) as session:
        return enqueue(session, import_jobs.JOB_TYPE, body).id


def job(lab: dict[str, Any], job_id: str) -> JobRecord:
    with session_scope(lab["factory"]) as session:
        record = session.get(JobRecord, job_id)
        assert record is not None
        session.expunge(record)
        return record


def imported(lab: dict[str, Any], upload_id: str) -> tuple[str, dict[str, Any]]:
    with session_scope(lab["factory"]) as session:
        upload = session.get(UploadRecord, upload_id)
        assert upload is not None
        text = upload_path(lab["settings"], upload).read_text(encoding="utf-8")
        source = upload_source(lab["settings"], upload)
        assert source is not None
        return text, source


def links(text: str) -> list[str]:
    return re.findall(r"game/live/(\d+)", text)


def test_import_keeps_standard_games_and_records_the_source(lab: dict[str, Any]) -> None:
    job_id = start(lab)
    assert run_job_now(lab["settings"], job_id, log=lambda _m: None) == "completed"
    result = json.loads(job(lab, job_id).result_json or "{}")
    assert result["games"] == 7
    assert result["skipped_variants"] == 1
    assert result["months"] == ["2026-03", "2026-02", "2026-01"]
    text, source = imported(lab, result["upload_id"])
    assert sorted(links(text), key=int) == ["1", "2", "4", "5", "6", "7", "8"]
    assert source["kind"] == "chesscom"
    assert source["licence"] == CHESSCOM_LICENCE
    assert source["redistribution"] == "not cleared"
    assert source["username"] == "alpha"
    assert result["filename"] == "chesscom-alpha-2026-01_2026-03.pgn"


def test_filters_and_cap_keep_the_newest_games(lab: dict[str, Any]) -> None:
    job_id = start(lab, time_classes=["blitz"], rated_only=True, max_games=2)
    assert run_job_now(lab["settings"], job_id, log=lambda _m: None) == "completed"
    result = json.loads(job(lab, job_id).result_json or "{}")
    text, source = imported(lab, result["upload_id"])
    assert links(text) == ["7", "8"]  # March first; the cap stops before February
    assert result["months"] == ["2026-03"]
    assert source["filters"] == {
        "rules": "chess",
        "time_classes": ["blitz"],
        "rated_only": True,
        "max_games": 2,
    }
    # Months after the cap are never requested.
    assert not any("2026/01" in url for url in lab["api"].requests)


def test_cancel_and_resume_gives_the_same_file(lab: dict[str, Any]) -> None:
    job_id = start(lab)

    def cancel_once(url: str) -> None:
        if url.endswith("2026/03"):
            with session_scope(lab["factory"]) as session:
                request_cancel(session, job_id)
            lab["api"].on_request = None

    lab["api"].on_request = cancel_once
    assert run_job_now(lab["settings"], job_id, log=lambda _m: None) == "cancelled"
    stopped = job(lab, job_id)
    assert stopped.progress_note == "2026-03 done (2 games kept so far)"
    checkpoint = json.loads(stopped.checkpoint_json or "{}")
    assert checkpoint["month_index"] == 1
    assert checkpoint["wanted"] == ["2026-03", "2026-02", "2026-01"]

    with session_scope(lab["factory"]) as session:
        request_resume(session, job_id)
    assert run_job_now(lab["settings"], job_id, log=lambda _m: None) == "completed"
    result = json.loads(job(lab, job_id).result_json or "{}")
    text, _ = imported(lab, result["upload_id"])
    assert sorted(links(text), key=int) == ["1", "2", "4", "5", "6", "7", "8"]
    assert len(links(text)) == 7  # nothing written twice
    requests = lab["api"].requests
    assert requests["https://api.chess.com/pub/player/alpha/games/archives"] == 1
    assert requests["https://api.chess.com/pub/player/alpha/games/2026/03"] == 1


def test_cancel_during_the_last_month_is_honoured(lab: dict[str, Any]) -> None:
    job_id = start(lab, first_month="2026-03")

    def cancel_once(url: str) -> None:
        if url.endswith("2026/03"):
            with session_scope(lab["factory"]) as session:
                request_cancel(session, job_id)
            lab["api"].on_request = None

    lab["api"].on_request = cancel_once
    assert run_job_now(lab["settings"], job_id, log=lambda _m: None) == "cancelled"
    with session_scope(lab["factory"]) as session:
        request_resume(session, job_id)
    assert run_job_now(lab["settings"], job_id, log=lambda _m: None) == "completed"
    assert json.loads(job(lab, job_id).result_json or "{}")["games"] == 2
    assert lab["api"].requests["https://api.chess.com/pub/player/alpha/games/2026/03"] == 1


def test_queued_dataset_inherits_the_not_cleared_provenance(lab: dict[str, Any]) -> None:
    job_id = start(lab, dataset={"name": "Alpha blitz", "max_per_game": 2})
    assert run_job_now(lab["settings"], job_id, log=lambda _m: None) == "completed"
    result = json.loads(job(lab, job_id).result_json or "{}")
    assert (
        run_job_now(lab["settings"], result["dataset_job_id"], log=lambda _m: None) == "completed"
    )
    with session_scope(lab["factory"]) as session:
        dataset = session.get(DatasetRecord, result["dataset_id"])
        assert dataset is not None
        assert dataset.status == "available"
        assert dataset.row_count > 0
        provenance = json.loads(dataset.provenance_json or "{}")
    assert provenance["licence"] == CHESSCOM_LICENCE
    assert provenance["source_name"] == "Chess.com Published-Data API"
    assert provenance["source_date"] == "2026-01 to 2026-03"


def test_datasets_built_later_from_the_upload_inherit_it_too(lab: dict[str, Any]) -> None:
    job_id = start(lab)
    run_job_now(lab["settings"], job_id, log=lambda _m: None)
    upload_id = json.loads(job(lab, job_id).result_json or "{}")["upload_id"]
    with session_scope(lab["factory"]) as session:
        dataset, _ = create_dataset(
            session, lab["settings"], "Later", PgnParams(upload_id=upload_id, max_games=10)
        )
        assert json.loads(dataset.provenance_json or "{}")["licence"] == CHESSCOM_LICENCE


def test_no_games_in_range_fails_cleanly(lab: dict[str, Any]) -> None:
    job_id = start(lab, first_month="2025-01", last_month="2025-06")
    assert run_job_now(lab["settings"], job_id, log=lambda _m: None) == "failed"
    assert "no games between" in (job(lab, job_id).status_reason or "")
    imports = lab["settings"].data_dir / "uploads" / "local" / ".imports"
    assert not any(imports.glob("*.partial"))


def test_unknown_player_fails_cleanly(lab: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chesscom, "urllib_transport", lambda *a: HttpResponse(404, {}, b""))
    job_id = start(lab)
    assert run_job_now(lab["settings"], job_id, log=lambda _m: None) == "failed"
    assert "Chess.com has no player" in (job(lab, job_id).status_reason or "")


def test_public_mode_refuses_to_run(tmp_path: Path) -> None:
    from tests.test_public_mode import public_settings

    settings = public_settings(tmp_path)
    with pytest.raises(RuntimeError, match="local research lab"):
        import_jobs.run_import(None, {}, settings)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"username": "x"}, "3 to 25"),
        ({"first_month": "2026-13"}, "Not a month"),
        ({"first_month": "2026-04"}, "before it starts"),
        ({"first_month": "2023-01"}, "At most 24 months"),
        ({"max_games": 0}, "greater than or equal to 1"),
        ({"time_classes": ["hyper"]}, "Input should be"),
        ({"extra": 1}, "Extra inputs"),
    ],
)
def test_params_are_validated(payload: dict[str, Any], message: str) -> None:
    from pydantic import ValidationError

    body = {"username": "alpha", "first_month": "2026-01", "last_month": "2026-03", **payload}
    with pytest.raises(ValidationError, match=message):
        import_jobs.ChessComImportParams.model_validate(body)


# ---------------------------------------------------------------- API


def test_api_lists_months_and_queues_an_import(lab: dict[str, Any]) -> None:
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(lab["settings"])) as api:
        info = api.get("/api/sources/chesscom").json()
        assert info["contact_configured"] is True
        assert info["redistribution"] == "not cleared"

        months = api.get("/api/sources/chesscom/archives", params={"username": "Alpha"}).json()
        assert months == {"username": "alpha", "months": ["2026-03", "2026-02", "2026-01"]}

        bad = api.get("/api/sources/chesscom/archives", params={"username": "../x"})
        assert bad.status_code == 422
        assert bad.json()["detail"]["type"] == "chesscom_invalid"

        res = api.post(
            "/api/sources/chesscom/imports",
            json={"username": "alpha", "first_month": "2026-02", "last_month": "2026-01"},
        )
        assert res.status_code == 422
        assert "before it starts" in res.json()["detail"]["message"]

        res = api.post(
            "/api/sources/chesscom/imports",
            json={"username": "alpha", "first_month": "2026-01", "last_month": "2026-03"},
        )
        assert res.status_code == 202
        job_id = res.json()["job_id"]
        assert api.get(f"/api/jobs/{job_id}").json()["type"] == import_jobs.JOB_TYPE

    assert run_job_now(lab["settings"], job_id, log=lambda _m: None) == "completed"
    with TestClient(create_app(lab["settings"])) as api:
        uploads = api.get("/api/uploads").json()
        assert uploads[0]["source"]["kind"] == "chesscom"
        assert uploads[0]["source"]["games"] == 7


def test_api_reports_chesscom_failures(
    lab: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi.testclient import TestClient

    from app.main import create_app

    monkeypatch.setattr(chesscom, "urllib_transport", lambda *a: HttpResponse(404, {}, b""))
    with TestClient(create_app(lab["settings"])) as api:
        res = api.get("/api/sources/chesscom/archives", params={"username": "nobody"})
        assert res.status_code == 404
        assert res.json()["detail"]["message"] == "Chess.com has no player 'nobody'."


def test_api_routes_do_not_exist_in_public_mode(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from app.main import create_app
    from tests.test_public_mode import API, ORIGIN, public_settings

    settings = public_settings(tmp_path)
    init_data_dir(settings, allow_same_device=True)
    with TestClient(create_app(settings), base_url=API) as api:
        assert api.get("/api/sources/chesscom").status_code == 404
        assert (
            api.get("/api/sources/chesscom/archives", params={"username": "alpha"}).status_code
            == 404
        )
        write = {"Origin": ORIGIN, "X-MythLab-Client": "web"}
        assert api.post("/api/sources/chesscom/imports", json={}, headers=write).status_code == 404


# ---------------------------------------------------------------- CLI


def test_cli_lists_months_and_imports_with_a_dataset(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    from mythlab.cli import main

    assert main(["chesscom", "archives", "Alpha"], lab["settings"]) == 0
    assert capsys.readouterr().out.split() == ["2026-03", "2026-02", "2026-01"]

    argv = ["chesscom", "import", "alpha", "--from", "2026-02", "--to", "2026-03"]
    argv += ["--time-class", "blitz", "--dataset", "Alpha recent", "--now"]
    assert main(argv, lab["settings"]) == 0
    out = capsys.readouterr().out
    assert "queued as job" in out
    assert '"dataset_id"' in out
    assert "CHESSMYTHLAB_CHESSCOM_CONTACT is not set" not in out


def test_cli_rejects_bad_input(lab: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    from mythlab.cli import main

    assert main(["chesscom", "import", "alpha", "--from", "2026-3"], lab["settings"]) == 1
    assert "Not a month" in capsys.readouterr().err
