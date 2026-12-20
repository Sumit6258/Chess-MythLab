# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Puzzles: reading the Lichess file, rules checks, balanced selection,
collections and packs, the resumable download, the CLI and the API."""

from __future__ import annotations

import io
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

import chess
import pytest
from fastapi.testclient import TestClient

from mythlab.cli import main
from mythlab.config import Settings
from mythlab.puzzles import collections as store
from mythlab.puzzles.download import DownloadError, download, source_paths
from mythlab.puzzles.engine_check import EngineChecker, capped_limit
from mythlab.puzzles.lichess import LichessPuzzle, PuzzleFileError, ReadStats, read_puzzles
from mythlab.puzzles.selection import BANDS, MOTIFS, Filters, band_for, cell_targets, select, split
from mythlab.puzzles.validate import check_puzzle
from mythlab.storage import init_data_dir, run_doctor
from tests import puzzle_fixtures as fx


@pytest.fixture
def ready(settings: Settings) -> Settings:
    init_data_dir(settings, allow_same_device=True)
    return settings


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return fx.write(tmp_path / "lichess_db_puzzle.csv.zst", fx.rows())


def puzzle(
    fen: str, moves: str, themes: str = "fork", rating: int = 1500, pid: str = "Tabcd"
) -> LichessPuzzle:
    return LichessPuzzle(
        pid, fen, tuple(moves.split()), rating, 70, 90, 1000, tuple(themes.split()), fx.game_url(1)
    )


# ------------------------------------------------------------------ reading


class TestReader:
    def test_reads_compressed_and_plain_files_the_same(self, tmp_path: Path) -> None:
        data = fx.rows()
        a = list(read_puzzles(fx.write(tmp_path / "p.csv.zst", data)))
        b = list(read_puzzles(fx.write(tmp_path / "p.csv", data)))
        assert a == b
        assert a[0].id.startswith("T") and len(a[0].moves) % 2 == 0

    def test_counts_unusable_rows_instead_of_stopping(self, source: Path) -> None:
        stats = ReadStats()
        found = list(read_puzzles(source, stats))
        assert stats.rows == len(fx.rows())
        assert stats.rejected == Counter({"bad_moves": 1, "bad_fen": 1, "bad_id": 1})
        assert len(found) == stats.rows - 3

    def test_refuses_a_file_that_is_not_a_puzzle_csv(self, tmp_path: Path) -> None:
        path = tmp_path / "games.csv"
        path.write_text("Event,Site\nx,y\n")
        with pytest.raises(PuzzleFileError, match="missing column"):
            list(read_puzzles(path))

    def test_keeps_the_source_game(self) -> None:
        p = puzzle(chess.STARTING_FEN, "e2e4 e7e5")
        assert p.game_id == "G0000001"


# ------------------------------------------------------------------ rules


class TestValidation:
    def test_accepts_a_legal_line_and_reports_the_solver_position(self) -> None:
        checked = check_puzzle(puzzle(chess.STARTING_FEN, "e2e4 e7e5 g1f3 b8c6"))
        assert not isinstance(checked, str)
        assert checked.solver_moves == 2
        assert checked.start_key == "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq -"

    def test_mates(self) -> None:
        fen, moves = fx.back_rank_mates()[0]
        checked = check_puzzle(puzzle(fen, " ".join(moves), "mate mateIn1"))
        assert not isinstance(checked, str) and checked.ends_in_mate
        assert check_puzzle(puzzle(fen, " ".join(moves), "mate mateIn2")) == "mate_length_mismatch"
        assert check_puzzle(puzzle(fen, f"{moves[0]} g1h1", "mate")) == "mate_theme_without_mate"

    @pytest.mark.parametrize(
        ("fen", "moves", "reason"),
        [
            (chess.STARTING_FEN, "e2e4 e7e5 g1f3", "line_length"),
            (chess.STARTING_FEN, "e2e4 e7e4", "illegal_move"),
            ("8/8/8/8/8/8/8/Kk6 w - - 0 1", "a1a2 b1b2", "illegal_position"),
            ("4k3/8/8/8/8/8/8/K3R3 b - - 0 1", "e8d8 e1e8", None),
        ],
    )
    def test_rejects_lines_that_cannot_be_played(
        self, fen: str, moves: str, reason: str | None
    ) -> None:
        result = check_puzzle(puzzle(fen, moves))
        assert (result if isinstance(result, str) else None) == reason

    def test_a_line_cannot_continue_after_the_game_ends(self) -> None:
        # Fool's mate is complete after Qh4#; a puzzle cannot ask for moves after it.
        line = "f2f3 e7e5 g2g4 d8h4 a2a3 a7a6"
        assert check_puzzle(puzzle(chess.STARTING_FEN, line)) == "ends_early"


# ------------------------------------------------------------------ selection


class TestSelection:
    def test_splits_evenly(self) -> None:
        assert split(3000, 6) == [500] * 6
        assert split(7, 3) == [3, 2, 2]
        targets = cell_targets(3000)
        assert len(targets) == len(BANDS) * len(MOTIFS) and sum(targets.values()) == 3000
        assert band_for(999).id == "b1" and band_for(1000).id == "b2" and band_for(2900).id == "b6"  # type: ignore[union-attr]

    def test_is_balanced_across_bands_and_motifs(self, source: Path) -> None:
        chosen, stats = select(read_puzzles(source), total=120, seed=3)
        assert len(chosen) == 120
        by_band = Counter(s.band for s in chosen)
        assert by_band == Counter({b.id: 20 for b in BANDS})
        cells = Counter((s.band, s.motif) for s in chosen)
        assert all(n == 2 for n in cells.values()) and len(cells) == 60
        assert not stats.shortfall

    def test_is_deterministic_and_independent_of_file_order(self, tmp_path: Path) -> None:
        data = fx.rows()
        shuffled = list(data)
        random.Random(9).shuffle(shuffled)
        a, _ = select(read_puzzles(fx.write(tmp_path / "a.csv", data)), total=60, seed=7)
        b, _ = select(read_puzzles(fx.write(tmp_path / "b.csv", shuffled)), total=60, seed=7)
        c, _ = select(read_puzzles(fx.write(tmp_path / "c.csv", data)), total=60, seed=8)
        assert sorted(s.checked.puzzle.id for s in a) == sorted(s.checked.puzzle.id for s in b)
        assert {s.checked.puzzle.id for s in a} != {s.checked.puzzle.id for s in c}

    def test_never_selects_invalid_filtered_or_duplicate_puzzles(self, source: Path) -> None:
        chosen, stats = select(read_puzzles(source), total=600, seed=1)
        ids = [s.checked.puzzle.id for s in chosen]
        assert len(ids) == len(set(ids))
        assert len({s.checked.start_key for s in chosen}) == len(chosen)
        assert len({s.checked.puzzle.game_id for s in chosen}) == len(chosen)
        games = {s.checked.puzzle.game_id for s in chosen}
        assert not games & {f"G{n:07d}" for n in range(900001, 900009)}
        assert stats.invalid["illegal_move"] == 1 and stats.invalid["mate_theme_without_mate"] == 1
        assert stats.filtered["unpopular"] == 1 and stats.filtered["rating_uncertain"] == 1
        assert stats.filtered["no_listed_motif"] == 1
        for s in chosen:
            assert check_puzzle(s.checked.puzzle) == s.checked  # every solution re-validates

    def test_hands_a_missing_motif_share_to_the_others_and_reports_it(self, tmp_path: Path) -> None:
        data = [r for r in fx.rows() if not ("skewer" in r["Themes"] and int(r["Rating"]) < 1000)]
        chosen, stats = select(read_puzzles(fx.write(tmp_path / "p.csv", data)), total=120, seed=3)
        b1 = [s for s in chosen if s.band == "b1"]
        assert len(b1) == 20
        assert not any(s.motif == "skewer" for s in b1)
        assert stats.shortfall == {"b1/skewer": 2}

    def test_quality_filters(self) -> None:
        f = Filters(max_rating_deviation=80, min_popularity=50, min_plays=100, max_solver_moves=2)
        base = puzzle(chess.STARTING_FEN, "e2e4 e7e5")
        assert f.reason(base) is None
        assert f.reason(puzzle(chess.STARTING_FEN, "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6")) == "too_long"

    def test_an_engine_rejection_brings_in_the_next_candidate(self, source: Path) -> None:
        rejected: set[str] = set()

        def verifier(checked: Any) -> str | None:
            if checked.puzzle.id.endswith(("a", "e", "i")):
                rejected.add(checked.puzzle.id)
                return "engine_prefers_other"
            return None

        chosen, stats = select(read_puzzles(source), total=120, seed=3, verifier=verifier)
        assert len(chosen) == 120
        assert rejected and not rejected & {s.checked.puzzle.id for s in chosen}
        assert stats.engine_rejected["engine_prefers_other"] == len(rejected)


# ------------------------------------------------------------------ engine check


class ScriptedEngine:
    """Answers analyse() from a table of FEN -> (best move, expected score for the side to move)."""

    def __init__(self, table: dict[str, tuple[str, float]]) -> None:
        self.table = table
        self.calls = 0

    def analyse(self, board: chess.Board, _limit: Any, _multipv: int = 1) -> dict[str, Any]:
        self.calls += 1
        best, score = self.table.get(board.fen(), (next(iter(board.legal_moves)).uci(), 0.5))
        return {"lines": [{"best_move": best, "expected_score": score}]}


class TestEngineCheck:
    def test_limits_are_capped(self) -> None:
        assert capped_limit("nodes", 10_000_000).value == 2_000_000
        assert capped_limit("depth", 40).value == 22
        assert capped_limit("time", 60_000).value == 2000

    def test_a_final_mate_passes_without_a_search(self) -> None:
        fen, moves = fx.back_rank_mates()[0]
        engine = ScriptedEngine({})
        checked = check_puzzle(puzzle(fen, " ".join(moves), "mate mateIn1"))
        assert not isinstance(checked, str)
        assert EngineChecker(engine, capped_limit("nodes", 1000))(checked) is None  # type: ignore[arg-type]
        assert engine.calls == 0

    def test_the_stored_move_must_be_best_or_close_to_it(self) -> None:
        board = chess.Board()
        board.push_uci("e2e4")
        solver = board.fen()
        after = board.copy()
        after.push_uci("e7e5")
        checked = check_puzzle(puzzle(chess.STARTING_FEN, "e2e4 e7e5"))
        assert not isinstance(checked, str)
        limit = capped_limit("nodes", 1000)
        assert EngineChecker(ScriptedEngine({solver: ("e7e5", 0.5)}), limit)(checked) is None  # type: ignore[arg-type]
        # The engine prefers c7c5 at 0.55; after e7e5 White scores 0.50, so Black has 0.50: close enough.
        close = ScriptedEngine({solver: ("c7c5", 0.55), after.fen(): ("g1f3", 0.50)})
        assert EngineChecker(close, limit)(checked) is None  # type: ignore[arg-type]
        far = ScriptedEngine({solver: ("c7c5", 0.70), after.fen(): ("g1f3", 0.60)})
        assert EngineChecker(far, limit)(checked) == "engine_prefers_other"  # type: ignore[arg-type]


# ------------------------------------------------------------------ collections and packs


RECORD = {
    "source_name": "Lichess puzzle database",
    "source_url": "https://database.lichess.org/lichess_db_puzzle.csv.zst",
    "licence": "CC0-1.0",
    "size_bytes": 1,
    "sha256": "ab" * 32,
    "retrieved_at": "2026-12-20T07:00:00+00:00",
}


class TestCollections:
    def test_build_stores_provenance_balance_and_every_puzzle_field(
        self, ready: Settings, source: Path
    ) -> None:
        doc = store.build_collection(ready, source, RECORD, total=120, seed=3)
        assert store.COLLECTION_ID.match(doc["id"])
        saved = json.loads((ready.data_dir / "puzzles" / doc["id"] / "collection.json").read_text())  # type: ignore[operator]
        assert saved["source"]["licence"] == "CC0-1.0" and saved["source"]["sha256"] == "ab" * 32
        assert saved["selection"]["seed"] == 3 and saved["selection"]["total"] == 120
        assert saved["report"]["selected"] == 120 and saved["report"]["rows_read"] == len(fx.rows())
        # The rules check runs on shortlisted candidates; whatever failed it is counted and left out.
        assert set(saved["report"]["invalid_candidates"]) <= {
            "illegal_move",
            "mate_theme_without_mate",
        }
        first = saved["puzzles"][0]
        assert set(first) >= {
            "id",
            "fen",
            "moves",
            "rating",
            "rating_deviation",
            "popularity",
            "plays",
            "themes",
            "game_url",
            "band",
            "motif",
        }
        # The same inputs give the same collection ID.
        assert store.build_collection(ready, source, RECORD, total=120, seed=3)["id"] == doc["id"]

    def test_list_load_and_newest(self, ready: Settings, source: Path) -> None:
        a = store.build_collection(ready, source, RECORD, total=60, seed=1)
        b = store.build_collection(ready, source, RECORD, total=60, seed=2)
        listed = store.list_collections(ready)
        assert {d["id"] for d in listed} == {a["id"], b["id"]} and "puzzles" not in listed[0]
        assert store.load_collection(ready)["id"] == listed[0]["id"]
        with pytest.raises(store.CollectionError):
            store.load_collection(ready, "../etc/passwd")

    def test_packs_load_one_band_at_a_time(
        self, ready: Settings, source: Path, tmp_path: Path
    ) -> None:
        doc = store.build_collection(ready, source, RECORD, total=120, seed=3)
        out = tmp_path / "research"
        (out / "puzzles").mkdir(parents=True)
        (out / "puzzles" / "b9.json").write_text("{}")  # stale
        written = store.publish_pack(doc, out)
        assert [p.name for p in written] == [f"b{i}.json" for i in range(1, 7)] + ["index.json"]
        assert not (out / "puzzles" / "b9.json").exists()
        index = json.loads((out / "puzzles" / "index.json").read_text())
        assert index["format"] == "chess-mythlab-puzzles" and index["total"] == 120
        assert "puzzles" not in index and "CC0" in index["attribution"]
        assert [b["count"] for b in index["bands"]] == [20] * 6
        assert index["source"]["sha256"] == "ab" * 32
        band = json.loads((out / "puzzles" / "b3.json").read_text())
        assert len(band["puzzles"]) == 20 and all(
            1300 <= p["rating"] <= 1599 for p in band["puzzles"]
        )
        assert set(band["puzzles"][0]) == {
            "id",
            "fen",
            "moves",
            "rating",
            "themes",
            "motif",
            "popularity",
            "plays",
            "game_url",
        }
        with pytest.raises(store.CollectionError):
            store.pack_band(doc, "b0")


# ------------------------------------------------------------------ download


class FakeResponse:
    def __init__(
        self, status: int, body: bytes, headers: dict[str, str], fail_after: int | None = None
    ) -> None:
        self.status = status
        self.headers = headers
        self._body = io.BytesIO(body)
        self._fail_after = fail_after
        self._sent = 0

    def read(self, size: int) -> bytes:
        if self._fail_after is not None and self._sent >= self._fail_after:
            raise OSError("connection reset")
        block = self._body.read(min(size, 1000))
        self._sent += len(block)
        return block

    def close(self) -> None:
        pass


class FakeServer:
    """Serves ``body`` with Range support; ``drops`` makes the first responses fail part way."""

    def __init__(self, body: bytes, drops: int = 0, honour_range: bool = True) -> None:
        self.body = body
        self.drops = drops
        self.honour_range = honour_range
        self.requests: list[dict[str, str]] = []

    def __call__(self, url: str, headers: dict[str, str], _timeout: float) -> FakeResponse:
        self.requests.append(headers)
        fail = 2500 if self.drops > 0 else None
        self.drops -= 1
        start = int(headers["Range"].split("=")[1].rstrip("-")) if "Range" in headers else 0
        if start and self.honour_range:
            if start >= len(self.body):
                return FakeResponse(416, b"", {})
            part = self.body[start:]
            return FakeResponse(
                206,
                part,
                {
                    "content-range": f"bytes {start}-{len(self.body) - 1}/{len(self.body)}",
                    "content-length": str(len(part)),
                },
                fail,
            )
        return FakeResponse(200, self.body, {"content-length": str(len(self.body))}, fail)


class TestDownload:
    def test_downloads_into_the_data_directory_and_records_the_source(
        self, ready: Settings
    ) -> None:
        body = bytes(range(256)) * 40
        record = download(
            ready, allow_same_device=True, opener=FakeServer(body), sleep=lambda _s: None
        )
        final, partial, record_path = source_paths(ready)
        assert final.read_bytes() == body and not partial.exists()
        assert final.parent == ready.data_dir / "imports" / "lichess-puzzles"  # type: ignore[operator]
        assert record["size_bytes"] == len(body) and record["licence"] == "CC0-1.0"
        assert json.loads(record_path.read_text())["sha256"] == record["sha256"]

    def test_resumes_after_dropped_connections(self, ready: Settings) -> None:
        body = bytes(range(256)) * 40
        server = FakeServer(body, drops=2)
        download(ready, allow_same_device=True, opener=server, sleep=lambda _s: None)
        assert source_paths(ready)[0].read_bytes() == body
        # Each failing response delivers three 1,000-byte blocks before the connection drops.
        assert "Range" not in server.requests[0] and server.requests[1]["Range"] == "bytes=3000-"
        assert server.requests[2]["Range"] == "bytes=6000-"

    def test_restarts_when_the_server_ignores_range(self, ready: Settings) -> None:
        body = b"x" * 9000
        _, partial, _ = source_paths(ready)
        partial.parent.mkdir(parents=True, exist_ok=True)
        partial.write_bytes(b"y" * 100)
        download(
            ready,
            allow_same_device=True,
            opener=FakeServer(body, honour_range=False),
            sleep=lambda _s: None,
        )
        assert source_paths(ready)[0].read_bytes() == body

    def test_keeps_a_partial_file_that_the_doctor_does_not_call_an_orphan(
        self, ready: Settings
    ) -> None:
        body = b"z" * 30_000  # more than the retries can fetch at 3,000 bytes a response
        with pytest.raises(DownloadError, match="Run the command again"):
            download(
                ready,
                allow_same_device=True,
                opener=FakeServer(body, drops=99),
                sleep=lambda _s: None,
            )
        _, partial, _ = source_paths(ready)
        assert partial.exists() and 0 < partial.stat().st_size < len(body)
        assert run_doctor(ready).orphans == []

    def test_refuses_oversized_downloads(self, ready: Settings) -> None:
        with pytest.raises(DownloadError, match="cap"):
            download(ready, allow_same_device=True, max_bytes=1000, opener=FakeServer(b"q" * 5000))
        assert not source_paths(ready)[0].exists()

    def test_refuses_a_data_directory_on_the_repository_disk(self, ready: Settings) -> None:
        with pytest.raises(DownloadError, match="same disk"):
            download(ready, opener=FakeServer(b"q"))
        with pytest.raises(DownloadError, match="https"):
            download(ready, url="http://example.org/x", allow_same_device=True)

    def test_does_not_download_a_complete_file_again(self, ready: Settings) -> None:
        server = FakeServer(b"abc" * 1000)
        download(ready, allow_same_device=True, opener=server)
        again = download(ready, allow_same_device=True, opener=server)
        assert again["already_present"] is True and len(server.requests) == 1


# ------------------------------------------------------------------ CLI and API


class TestCommandsAndApi:
    def test_build_show_and_publish(
        self, ready: Settings, source: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert (
            main(
                ["puzzles", "build", "--source", str(source), "--count", "60", "--seed", "4"], ready
            )
            == 0
        )
        out = capsys.readouterr().out
        assert "60 puzzles" in out and "by band:  b1 10" in out
        assert main(["puzzles", "list"], ready) == 0
        target = tmp_path / "site"
        assert main(["puzzles", "publish", "--output", str(target), "--dry-run"], ready) == 0
        assert not (target / "puzzles").exists()
        assert main(["puzzles", "publish", "--output", str(target)], ready) == 0
        assert json.loads((target / "puzzles" / "index.json").read_text())["total"] == 60

    def test_build_explains_a_missing_source(
        self, ready: Settings, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["puzzles", "build"], ready) == 1
        assert "mythlab puzzles download" in capsys.readouterr().err

    def test_download_needs_confirmation_without_a_terminal(
        self, ready: Settings, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["puzzles", "download"], ready) == 1
        assert "--yes" in capsys.readouterr().err

    def test_api_serves_the_newest_collection_as_packs(self, ready: Settings, source: Path) -> None:
        from app.main import create_app

        with TestClient(create_app(ready)) as client:
            missing = client.get("/api/puzzles/index.json")
            assert missing.status_code == 404 and missing.json()["detail"]["type"] == "no_puzzles"
            store.build_collection(ready, source, RECORD, total=60, seed=2)
            index = client.get("/api/puzzles/index.json").json()
            assert index["total"] == 60 and index["bands"][0]["file"] == "b1.json"
            band = client.get("/api/puzzles/b2.json").json()
            assert band["band"] == "b2" and len(band["puzzles"]) == 10
            assert client.get("/api/puzzles/b0.json").status_code == 404
