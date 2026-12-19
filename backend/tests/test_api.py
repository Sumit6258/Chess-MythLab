# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""HTTP API: validation, error shapes and happy paths."""

from __future__ import annotations

import chess
from fastapi.testclient import TestClient

from tests.conftest import FIXTURES


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json()["status"] == "ok"


class TestBoardState:
    def test_default_start(self, client: TestClient) -> None:
        body = client.post("/api/board/state", json={}).json()
        assert body["start_fen"] == chess.STARTING_FEN
        assert body["state"]["turn"] == "white"
        assert len(body["state"]["legal_moves"]) == 20

    def test_moves_are_replayed(self, client: TestClient) -> None:
        body = client.post("/api/board/state", json={"moves": ["e2e4", "e7e5"]}).json()
        assert [m["san"] for m in body["moves"]] == ["e4", "e5"]
        assert body["state"]["turn"] == "white"

    def test_illegal_move_names_the_index(self, client: TestClient) -> None:
        res = client.post("/api/board/state", json={"moves": ["e2e4", "e2e4"]})
        assert res.status_code == 422
        detail = res.json()["detail"]
        assert detail["type"] == "move_error"
        assert detail["index"] == 1

    def test_bad_fen_lists_problems(self, client: TestClient) -> None:
        res = client.post("/api/board/state", json={"start_fen": "8/8/8/8/8/8/8/8 w - - 0 1"})
        assert res.status_code == 422
        detail = res.json()["detail"]
        assert detail["type"] == "fen_error"
        assert {p["code"] for p in detail["problems"]} == {"empty_board", "missing_king"}

    def test_schema_rejects_garbage_moves(self, client: TestClient) -> None:
        res = client.post("/api/board/state", json={"moves": ["<script>"]})
        assert res.status_code == 422


def test_features(client: TestClient) -> None:
    body = client.get("/api/board/features", params={"fen": chess.STARTING_FEN}).json()
    assert body["position_id"] == "pos_05bd4852088c5cfd"
    assert body["features"]["white"]["bishop_pair"] is True


class TestPgn:
    def test_import(self, client: TestClient) -> None:
        text = (FIXTURES / "pgn" / "sample_games.pgn").read_text(encoding="utf-8")
        fools = "[Event" + text.split("[Event")[3]
        body = client.post("/api/board/pgn/import", json={"pgn": fools}).json()
        assert body["result"] == "0-1"
        assert body["state"]["outcome"]["termination"] == "checkmate"
        assert body["moves"][-1]["san"] == "Qh4#"

    def test_import_rejects_empty_text(self, client: TestClient) -> None:
        assert client.post("/api/board/pgn/import", json={"pgn": ""}).status_code == 422

    def test_import_reports_a_bad_fen_tag_as_a_client_error(self, client: TestClient) -> None:
        res = client.post("/api/board/pgn/import", json={"pgn": '[FEN "bad"]\n\n1. e4 *'})
        assert res.status_code == 422
        assert res.json()["detail"]["type"] == "fen_error"

    def test_import_reports_an_unknown_variant_as_a_client_error(self, client: TestClient) -> None:
        res = client.post("/api/board/pgn/import", json={"pgn": '[Variant "Foo"]\n\n1. e4 *'})
        assert res.status_code == 422

    def test_export(self, client: TestClient) -> None:
        body = client.post(
            "/api/board/pgn/export", json={"moves": ["d2d4", "d7d5"], "headers": {"White": "Me"}}
        ).json()
        assert "1. d4 d5" in body["pgn"]
        assert '[White "Me"]' in body["pgn"]

    def test_export_rejects_bad_header_names(self, client: TestClient) -> None:
        res = client.post("/api/board/pgn/export", json={"headers": {"Bad Name!": "x"}})
        assert res.status_code == 422


class TestSystem:
    def test_storage(self, client: TestClient) -> None:
        assert client.get("/api/system/storage").json()["state"] == "uninitialised"

    def test_diagnostics(self, client: TestClient) -> None:
        body = client.get("/api/system/diagnostics", params={"sizes": False}).json()
        assert "verdict" in body
        assert "sizes" not in body

    def test_about_names_the_owner(self, client: TestClient) -> None:
        body = client.get("/api/system/about").json()
        assert body["owner"] == "Sumit Suman"
        assert body["copyright"] == "Copyright © 2026 Sumit Suman. All rights reserved."
        assert any(
            c["name"] == "python-chess" and c["licence"] == "GPL-3.0-or-later"
            for c in body["components"]
        )
