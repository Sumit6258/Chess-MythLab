# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Regression tests with real records from the Lichess puzzle database (CC0).

The rows below are copied unchanged from lichess_db_puzzle.csv.zst (downloaded
2026-12-20, SHA-256 5ca83388...f12a). The first Milestone 6 reader rejected
every one of them because the database writes game links as
https://lichess.org/game/<id>..., a form the synthetic fixtures did not use.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from mythlab.config import Settings
from mythlab.puzzles import collections as store
from mythlab.puzzles.lichess import ReadStats, parse_row, read_puzzles
from mythlab.puzzles.selection import select
from mythlab.puzzles.validate import check_puzzle
from mythlab.storage import init_data_dir
from tests import puzzle_fixtures as fx

REAL_ROWS = [
    {
        "PuzzleId": "00008",
        "FEN": "r6k/pp2r2p/4Rp1Q/3p4/8/1N1P2R1/PqP2bPP/7K b - - 0 24",
        "Moves": "f2g3 e6e7 b2b1 b3c1 b1c1 h6c1",
        "Rating": "1866",
        "RatingDeviation": "76",
        "Popularity": "95",
        "NbPlays": "10675",
        "Themes": "crushing hangingPiece long middlegame",
        "GameUrl": "https://lichess.org/game/787zsVup/black#48",
        "OpeningTags": "",
        "DailyDate": "",
    },
    {
        "PuzzleId": "0000D",
        "FEN": "5rk1/1p3ppp/pq3b2/8/8/1P1Q1N2/P4PPP/3R2K1 w - - 2 27",
        "Moves": "d3d6 f8d8 d6d8 f6d8",
        "Rating": "1460",
        "RatingDeviation": "75",
        "Popularity": "96",
        "NbPlays": "37953",
        "Themes": "advantage endgame short",
        "GameUrl": "https://lichess.org/game/F8M8OS71#53",
        "OpeningTags": "",
        "DailyDate": "",
    },
    {
        "PuzzleId": "0000H",
        "FEN": "r4rk1/pp3ppp/8/2bqp2b/3N4/P2Bn2P/1PPN1P2/R1BQ1RK1 w - - 1 15",
        "Moves": "d1h5 d5g2",
        "Rating": "916",
        "RatingDeviation": "78",
        "Popularity": "100",
        "NbPlays": "127",
        "Themes": "mate mateIn1 middlegame oneMove",
        "GameUrl": "https://lichess.org/game/EwHRkfas#29",
        "OpeningTags": "French_Defense French_Defense_Tarrasch_Variation",
        "DailyDate": "",
    },
]


@pytest.mark.parametrize(
    ("row", "game"), list(zip(REAL_ROWS, ["787zsVup", "F8M8OS71", "EwHRkfas"], strict=True))
)
def test_real_rows_parse_and_replay(row: dict[str, str], game: str) -> None:
    parsed = parse_row(row)
    assert not isinstance(parsed, str), parsed
    assert parsed.id == row["PuzzleId"] and parsed.rating == int(row["Rating"])
    assert parsed.game_url == row["GameUrl"] and parsed.game_id == game
    checked = check_puzzle(parsed)
    assert not isinstance(checked, str), checked


def test_both_game_link_forms_are_read() -> None:
    short = dict(REAL_ROWS[0], GameUrl="https://lichess.org/787zsVup/black#48")
    parsed = parse_row(short)
    assert not isinstance(parsed, str) and parsed.game_id == "787zsVup"
    for bad in (
        "https://lichess.org/game/",
        "https://example.org/game/787zsVup",
        "javascript:alert(1)",
    ):
        assert parse_row(dict(REAL_ROWS[0], GameUrl=bad)) == "bad_game_url"


def test_puzzles_from_one_real_game_are_duplicates_but_different_games_are_not(
    tmp_path: Path,
) -> None:
    same_game = dict(REAL_ROWS[0], PuzzleId="Tsame", GameUrl="https://lichess.org/game/787zsVup#50")
    other = dict(REAL_ROWS[0], PuzzleId="Tothr", GameUrl="https://lichess.org/game/Zz9Zz9Zz#12")
    other["FEN"] = "r6k/pp2r2p/4Rp1Q/3p4/8/PN1P2R1/PqP2bPP/7K b - - 0 24"  # plus a pawn on a3
    chosen, stats = select(
        read_puzzles(fx.write(tmp_path / "p.csv", [REAL_ROWS[0], same_game, other])),
        total=600,
        seed=0,
    )
    games = sorted(s.checked.puzzle.game_id for s in chosen)
    assert games == ["787zsVup", "Zz9Zz9Zz"]
    assert stats.duplicates["game"] + stats.duplicates["position"] >= 1


def test_every_stage_is_counted_on_real_rows(tmp_path: Path) -> None:
    read = ReadStats()
    path = fx.write(tmp_path / "real.csv.zst", REAL_ROWS)
    chosen, stats = select(read_puzzles(path, read), total=600, seed=0)
    assert read.rows == 3 and not read.rejected
    assert dict(stats.stages) == {
        "in_rating_range": 3,
        "with_listed_motif": 2,  # 0000D has no listed motif (advantage endgame short)
        "passed_quality_filters": 1,  # 0000H has 127 plays, under the 200 minimum
        "shortlisted_for_rules_check": 1,
        "passed_rules_check": 1,
        "selected": 1,
    }
    assert stats.filtered == {"no_listed_motif": 1, "few_plays": 1}
    assert [s.checked.puzzle.id for s in chosen] == ["00008"]


def test_a_build_from_real_rows_keeps_ids_ratings_and_links(
    settings: Settings, tmp_path: Path
) -> None:
    init_data_dir(settings, allow_same_device=True)
    path = fx.write(tmp_path / "real.csv.zst", REAL_ROWS)
    record = {
        "sha256": "5ca83388981ff2f480ebc2e18f532bef820ec89312ec0583cd5c19a9d52ef12a",
        "size_bytes": 1,
    }
    doc = store.build_collection(settings, path, record, total=600, seed=0)
    assert doc["report"]["stages"]["rows_read"] == 3 and doc["report"]["stages"]["selected"] == 1
    puzzle = doc["puzzles"][0]
    assert (puzzle["id"], puzzle["rating"], puzzle["game_url"]) == (
        "00008",
        1866,
        "https://lichess.org/game/787zsVup/black#48",
    )
    assert puzzle["themes"] == ["crushing", "hangingPiece", "long", "middlegame"]


def test_an_empty_build_says_which_stage_rejected_the_rows(
    settings: Settings, tmp_path: Path
) -> None:
    init_data_dir(settings, allow_same_device=True)
    broken = [dict(row, GameUrl="https://lichess.org/x") for row in REAL_ROWS]
    path = fx.write(tmp_path / "broken.csv.zst", broken)
    with pytest.raises(store.CollectionError) as caught:
        store.build_collection(settings, path, {"sha256": "x"}, total=600, seed=0)
    message = str(caught.value)
    assert "nothing was written" in message
    assert "rows read" in message and '"bad_game_url": 3' in message
    assert not (settings.data_dir / "puzzles").exists() or not any(
        (settings.data_dir / "puzzles").iterdir()
    )  # type: ignore[operator]
