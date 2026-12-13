# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Phase 4: experiment specs, templates, vocabulary, transforms, population and locking.

Exit criteria tested here: a locked spec cannot be modified (through the ORM
or raw SQL); unknown variables are rejected at every level; ``verify``
reproduces a locked spec and its positions exactly, and notices tampering.
"""

from __future__ import annotations

import copy
import json
import sqlite3
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import chess
import polars as pl
import pytest
from hypothesis import given
from hypothesis import settings as hsettings
from hypothesis import strategies as st
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from mythlab.compiler import population, service
from mythlab.compiler.extract import parse_question
from mythlab.compiler.spec import ExperimentSpec, ReplacePiece, canonical_json, spec_sha256
from mythlab.compiler.templates import (
    TemplateError,
    build_spec,
    check_against_template,
    get_template,
    list_templates,
)
from mythlab.compiler.transforms import CENTRE, RIM, bishop_pair_owner, build_variant
from mythlab.compiler.vocabulary import load_vocabulary
from mythlab.database import make_engine, make_session_factory, session_scope, upgrade_database
from mythlab.database.models import (
    ExperimentLockedError,
    ExperimentPositionRecord,
    ExperimentRecord,
)
from mythlab.position_foundry.reader import scan
from mythlab.position_foundry.service import DatasetError, availability, remove_dataset
from mythlab.storage import init_data_dir
from tests.compiler_fixtures import (
    bishop_pair_fens,
    build_fen_dataset,
    reproducible_profile,
    rim_knight_fens,
)
from tests.conftest import make_settings

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake engine wrapper is a shell script"
)

BP = "minor_piece_pair_substitution"
RIM_T = "knight_rim_relocation"
LOOSE = {"openness": "any", "phase": "any", "quiet": False, "eval_window_cp": "none"}


def spec_for(template_id: str = BP, **overrides: Any) -> ExperimentSpec:
    values: dict[str, Any] = {
        "hypothesis_id": "MYTH-0001",
        "title": None,
        "question": "q",
        "datasets": ["ds_x"],
        "engine_profile_id": "prof_x",
        "n_units": 40,
        "seed": 3,
    }
    parameters = overrides.pop("parameters", None)
    values.update(overrides)
    return build_spec(get_template(template_id), parameters, **values)


# ------------------------------------------------------------------ fixtures


@pytest.fixture
def lab(tmp_path: Path, fake_engine: Callable[..., Path]) -> Iterator[dict[str, Any]]:
    settings = make_settings(tmp_path, stockfish_path=fake_engine())
    init_data_dir(settings, allow_same_device=True)
    upgrade_database(settings)
    factory = make_session_factory(make_engine(settings))
    yield {
        "settings": settings,
        "factory": factory,
        "profile": reproducible_profile(factory, settings, fake_engine()),
        "engine_path": fake_engine(),
    }


@pytest.fixture
def bp_dataset(lab: dict[str, Any]) -> str:
    return build_fen_dataset(lab["factory"], lab["settings"], bishop_pair_fens(300))


@pytest.fixture
def rim_dataset(lab: dict[str, Any]) -> str:
    return build_fen_dataset(lab["factory"], lab["settings"], rim_knight_fens(200), name="rim")


def make_draft(
    session: Session, lab: dict[str, Any], dataset: str, template_id: str = BP, **kw: Any
) -> ExperimentRecord:
    args: dict[str, Any] = {
        "owner_id": "local",
        "template_id": template_id,
        "template_version": None,
        "parameters": LOOSE,
        "title": None,
        "question": "Is the bishop pair better than two knights?",
        "datasets": [dataset],
        "engine_profile_id": lab["profile"],
        "n_units": 30,
        "seed": 1,
        "origins": ["imported_fen"],
    }
    args.update(kw)
    return service.create_experiment(session, **args)


def locked(lab: dict[str, Any], dataset: str, **kw: Any) -> str:
    with session_scope(lab["factory"]) as session:
        record = make_draft(session, lab, dataset, **kw)
        service.lock_experiment(session, lab["settings"], record, None, None)
        return record.id


# ------------------------------------------------------------------ the spec


def test_built_spec_is_canonical_and_hash_is_stable() -> None:
    spec = spec_for(parameters=LOOSE)
    data = json.loads(canonical_json(spec))
    shuffled = dict(reversed(list(data.items())))  # same content, different key order
    again = ExperimentSpec.model_validate(shuffled)
    assert canonical_json(again) == canonical_json(spec)
    assert spec_sha256(again) == spec_sha256(spec)
    assert spec_sha256(spec_for(parameters=LOOSE, seed=4)) != spec_sha256(spec)
    assert spec.original_arm == "BB"


@pytest.mark.parametrize(
    "path",
    [
        (),
        ("population",),
        ("sample",),
        ("decision",),
        ("claim",),
        ("evaluator",),
        ("metric",),
        ("arms", 1),
        ("arms", 1, "transform"),
    ],
)
def test_unknown_fields_are_rejected_at_every_level(path: tuple[Any, ...]) -> None:
    data = json.loads(canonical_json(spec_for()))
    target = data
    for key in path:
        target = target[key]
    target["surprise"] = 1
    with pytest.raises(ValidationError, match="surprise"):
        ExperimentSpec.model_validate(data)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d["population"]["filters"].update({"mood": "bold"}), "unknown filter"),
        (lambda d: d["population"]["filters"].update({"phase": {"min": 2}}), "phase"),
        (lambda d: d["population"].update({"constructed_position_checks": []}), "legal"),
        (lambda d: d["population"].update({"datasets": ["a", "a"]}), "twice"),
        (lambda d: d["decision"].update({"rope": [-0.01, 0.03]}), "symmetric"),
        (lambda d: d["decision"].update({"min_units": 999}), "min_units"),
        (lambda d: d["claim"].update({"compare": ["BB", "QQ"]}), "QQ"),
        (lambda d: d["arms"][0].update({"transform": d["arms"][2]["transform"]}), "original"),
        (lambda d: d["sample"].update({"n_units": 5}), "n_units"),
        (lambda d: d.update({"spec_version": 2}), "spec_version"),
    ],
)
def test_invalid_specs_are_rejected(change: Callable[[dict[str, Any]], Any], message: str) -> None:
    data = json.loads(canonical_json(spec_for()))
    change(data)
    with pytest.raises(ValidationError, match=message):
        ExperimentSpec.model_validate(data)


def test_replace_piece_rules() -> None:
    with pytest.raises(ValidationError):
        ReplacePiece.model_validate(
            {"type": "replace_piece", "piece": "B", "with": "N", "select": "one_of_pair"}
        )
    with pytest.raises(ValidationError):
        ReplacePiece.model_validate(
            {"type": "replace_piece", "piece": "B", "with": "B", "select": "both"}
        )


# ------------------------------------------------------------------ templates


def test_templates_load_and_build() -> None:
    ids = sorted((t.id, t.version) for t in list_templates())
    assert ids == [(RIM_T, 1), (BP, 1)] or ids == [(BP, 1), (RIM_T, 1)]
    open_bp = spec_for()
    assert open_bp.population.filters["openness_index"] == {"min": 0.6}
    assert open_bp.population.filters["opponent_minor_pieces"] == {"exactly": {"B": 1, "N": 1}}
    assert open_bp.claim.compare == ("BB", "NN")
    rim = spec_for(RIM_T)
    assert rim.claim.compare == ("RIM", "CENTRE")
    assert rim.claim.direction == "less"
    assert "abs_eval_cp_max" in rim.population.filters  # deferred to Phase 5


@pytest.mark.parametrize(
    ("parameters", "kw", "message"),
    [
        ({"colour": "white"}, {}, "Unknown parameter"),
        ({"openness": "wide"}, {}, "must be one of"),
        ({}, {"origins": ["random_legal"]}, "accepts positions of origin"),
    ],
)
def test_template_inputs_are_checked(
    parameters: dict[str, Any], kw: dict[str, Any], message: str
) -> None:
    with pytest.raises(TemplateError, match=message):
        spec_for(parameters=parameters, **kw)


def test_hand_edited_spec_must_keep_the_template_design() -> None:
    base = json.loads(canonical_json(spec_for()))
    arms = copy.deepcopy(base)
    arms["arms"][2]["transform"]["select"] = "one_of_pair"
    arms["arms"][2]["transform"]["rule"] = "seeded_random"
    fixed = copy.deepcopy(base)
    fixed["population"]["filters"]["opponent_minor_pieces"] = {"exactly": {"B": 0, "N": 2}}
    checks = copy.deepcopy(base)
    checks["population"]["constructed_position_checks"] = ["legal"]
    for data, message in ((arms, "arms"), (fixed, "fixed"), (checks, "checks")):
        with pytest.raises(TemplateError, match=message):
            check_against_template(ExperimentSpec.model_validate(data))
    check_against_template(ExperimentSpec.model_validate(base))  # unchanged passes


# ------------------------------------------------------------------ vocabulary


@pytest.mark.parametrize(
    ("question", "template", "parameters"),
    [
        (
            "Is the bishop pair better than two knights in open middlegames?",
            BP,
            {
                "compare": "BB_vs_NN",
                "direction": "greater",
                "openness": "open",
                "phase": "middlegame",
            },
        ),
        (
            "Are two knights better than the bishop pair in closed positions?",
            BP,
            {"compare": "BB_vs_NN", "direction": "less", "openness": "closed"},
        ),
        (
            "Is bishop and knight worse than two knights in endgames without queens?",
            BP,
            {"compare": "BN_vs_NN", "direction": "less", "phase": "endgame", "queens": "absent"},
        ),
        ("Is a knight on the rim dim?", RIM_T, {"direction": "less"}),
    ],
)
def test_questions_map_to_templates(
    question: str, template: str, parameters: dict[str, Any]
) -> None:
    result = parse_question(question)
    assert result.template == template
    assert result.parameters == parameters
    assert result.unsupported == []
    # Whatever the parser sets is accepted by the template.
    spec_for(template, parameters=result.parameters)


def test_unsupported_phrases_are_reported_never_guessed() -> None:
    result = parse_question("Is a rook on the seventh rank strong?")
    assert result.template is None
    assert result.parameters == {}
    assert [u.phrase for u in result.unsupported] == ["rook", "seventh rank strong"]
    assert any("No template matches" in m for m in result.messages)
    typo = parse_question("Is the bishop pair better than two knigths?")
    assert typo.unsupported[0].phrase == "knigths"
    assert "two knights" in typo.unsupported[0].suggestions


def test_mixed_templates_are_refused() -> None:
    result = parse_question("Is the bishop pair better than a knight on the rim?")
    assert result.template is None
    assert any("several templates" in m for m in result.messages)


def test_vocabulary_entries_are_consistent() -> None:
    vocab = load_vocabulary()
    phrases = [p.lower() for e in vocab.entries for p in e.phrases]
    assert len(phrases) == len(set(phrases))
    assert all(isinstance(word, str) for word in vocab.ignore)
    templates = {t.id: t for t in list_templates()}
    for entry in vocab.entries:
        if "template" in entry.sets:
            assert entry.sets["template"] in templates
        if "parameter" in entry.sets:
            name, value = entry.sets["parameter"], entry.sets.get("value")
            owners = [t for t in templates.values() if name in t.parameters]
            assert owners, f"{entry.concept}: no template has parameter {name}"
            assert any(value in t.parameters[name].values for t in owners), entry.concept


# ------------------------------------------------------------------ transforms


def _owner_pieces(board: chess.Board, colour: chess.Color) -> dict[int, chess.Piece]:
    return {sq: p for sq, p in board.piece_map().items() if p.color == colour}


def test_minor_piece_substitution_changes_only_the_bishops() -> None:
    spec = spec_for(parameters=LOOSE)
    transforms = {a.id: a.transform for a in spec.arms}
    built = 0
    for fen in bishop_pair_fens(80):
        board = chess.Board(fen)
        owner = bishop_pair_owner(board)
        assert owner is not None
        for arm in ("BN", "NN"):
            transform = transforms[arm]
            assert transform is not None
            variant = build_variant(
                board, transform, owner, seed=1, position_id=fen, arm_id=arm, checks=["legal"]
            )
            if variant.board is None:
                continue
            built += 1
            after = variant.board
            assert after.is_valid()
            assert after.turn == board.turn
            assert _owner_pieces(after, not owner) == _owner_pieces(board, not owner)
            bishops = len(after.pieces(chess.BISHOP, owner))
            assert bishops == (1 if arm == "BN" else 0)
            for square, piece in _owner_pieces(board, owner).items():
                if piece.piece_type != chess.BISHOP:
                    assert after.piece_at(square) == piece
                else:
                    assert after.piece_at(square) in (piece, chess.Piece(chess.KNIGHT, owner))
            assert set(variant.changed) <= {
                chess.square_name(s) for s in board.pieces(chess.BISHOP, owner)
            }
    assert built > 50


def test_seeded_choice_is_reproducible() -> None:
    spec = spec_for(parameters=LOOSE)
    transform = next(a.transform for a in spec.arms if a.id == "BN")
    assert transform is not None
    choices = set()
    for seed in range(12):
        picks = set()
        for _ in range(3):
            board = chess.Board(bishop_pair_fens(1)[0])
            owner = bishop_pair_owner(board)
            assert owner is not None
            variant = build_variant(
                board, transform, owner, seed=seed, position_id="p", arm_id="BN", checks=["legal"]
            )
            picks.add(json.dumps(variant.changed))
        assert len(picks) == 1  # same seed, same choice
        choices |= picks
    assert len(choices) == 2  # across seeds both bishops get picked


def test_rim_knight_moves_to_the_nearest_valid_centre_square() -> None:
    transform = next(a.transform for a in spec_for(RIM_T).arms if a.id == "CENTRE")
    assert transform is not None
    for fen in rim_knight_fens(60):
        board = chess.Board(fen)
        variant = build_variant(
            board, transform, board.turn, seed=0, position_id=fen, arm_id="CENTRE", checks=["legal"]
        )
        assert variant.board is not None
        ((target, move),) = variant.changed.items()
        source = chess.parse_square(move.split(":")[1].split(">")[0])
        assert RIM & chess.BB_SQUARES[source]
        # Independently: the closest empty centre square that leaves a valid position.
        valid = []
        for square in chess.SquareSet(CENTRE):
            if board.piece_at(square) is not None:
                continue
            trial = board.copy(stack=False)
            trial.remove_piece_at(source)
            trial.set_piece_at(square, chess.Piece(chess.KNIGHT, board.turn))
            if trial.is_valid():
                valid.append((chess.square_distance(source, square), square))
        assert chess.parse_square(target) == min(valid)[1]


@hsettings(max_examples=60, deadline=None)
@given(
    st.lists(st.integers(min_value=0, max_value=10_000), min_size=8, max_size=60),
    st.integers(0, 99),
)
def test_every_accepted_variant_is_a_legal_position(moves: list[int], seed: int) -> None:
    """Random games: whatever variant passes the checks is legal, with the move order kept."""
    board = chess.Board()
    for pick in moves:
        legal = list(board.legal_moves)
        if not legal:
            break
        board.push(legal[pick % len(legal)])
    board = chess.Board(board.fen())
    checks = ["legal", "side_not_to_move_not_in_check", "no_hanging_substituted_piece"]
    spec = spec_for(parameters=LOOSE)
    owner = bishop_pair_owner(board)
    arms = [
        (a.transform, owner) for a in spec.arms if a.transform is not None and owner is not None
    ]
    arms += [(a.transform, board.turn) for a in spec_for(RIM_T).arms if a.transform is not None]
    for transform, colour in arms:
        assert transform is not None and colour is not None
        variant = build_variant(
            board, transform, colour, seed=seed, position_id="h", arm_id="X", checks=checks
        )
        if variant.board is not None:
            after = variant.board
            assert after.is_valid()
            assert not after.was_into_check()
            assert after.turn == board.turn
            assert len(after.piece_map()) == len(board.piece_map())


# ------------------------------------------------------------------ population


def _independent_eligible(folder: Path) -> int:
    """Count bishop-pair units straight from the stored FENs, without the compiler's code."""
    frame = scan(folder)
    assert frame is not None
    count = 0
    for fen in frame.select("fen").collect().to_series():
        board = chess.Board(fen)
        pairs = []
        for colour in (chess.WHITE, chess.BLACK):
            bishops = board.pieces(chess.BISHOP, colour)
            light = any((chess.square_file(s) + chess.square_rank(s)) % 2 for s in bishops)
            dark = any(not (chess.square_file(s) + chess.square_rank(s)) % 2 for s in bishops)
            pairs.append(light and dark)
        if pairs[0] == pairs[1]:
            continue
        owner = chess.WHITE if pairs[0] else chess.BLACK
        opponent = not owner
        if (
            len(board.pieces(chess.BISHOP, opponent)) == 1
            and len(board.pieces(chess.KNIGHT, opponent)) == 1
        ):
            count += 1
    return count


def test_counts_match_an_independent_query(lab: dict[str, Any], bp_dataset: str) -> None:
    with session_scope(lab["factory"]) as session:
        record = make_draft(session, lab, bp_dataset)
        counts = service.count_experiment(session, lab["settings"], record, None)
        from mythlab.database.models import DatasetRecord

        folder = availability(lab["settings"], session.get(DatasetRecord, bp_dataset)).path
    assert folder is not None
    assert counts["rows_scanned"] == 300
    assert counts["eligible"] == _independent_eligible(folder) == 300
    assert counts["groups"] == 300  # each imported FEN is its own group


def test_dataset_filters_match_polars(lab: dict[str, Any], rim_dataset: str) -> None:
    with session_scope(lab["factory"]) as session:
        from mythlab.database.models import DatasetRecord

        folder = availability(lab["settings"], session.get(DatasetRecord, rim_dataset)).path
        assert folder is not None
        spec = spec_for(
            RIM_T,
            datasets=[rim_dataset],
            origins=["imported_fen"],
            parameters={
                "phase": "middlegame",
                "openness": "any",
                "quiet": False,
                "eval_window_cp": "none",
            },
        )
        candidates, counts = population.eligible({rim_dataset: folder}, spec)
    frame = scan(folder)
    assert frame is not None
    expected = frame.filter(
        (pl.col("phase") >= 0.3) & (pl.col("phase") < 0.8) & (pl.col("origin") == "imported_fen")
    ).collect()
    rim_ok = 0
    for fen in expected["fen"]:
        board = chess.Board(fen)
        if board.pieces(chess.KNIGHT, board.turn) & chess.SquareSet(RIM):
            rim_ok += 1
    assert counts["after_stored_column_filters"] == len(expected)
    assert len(candidates) == rim_ok


def test_draw_is_deterministic_and_respects_group_limits(
    lab: dict[str, Any], bp_dataset: str
) -> None:
    with session_scope(lab["factory"]) as session:
        from mythlab.database.models import DatasetRecord

        folder = availability(lab["settings"], session.get(DatasetRecord, bp_dataset)).path
    assert folder is not None
    dirs = {bp_dataset: folder}
    spec = spec_for(datasets=[bp_dataset], origins=["imported_fen"], parameters=LOOSE)
    first = population.draw(dirs, spec)
    again = population.draw(dirs, spec)
    assert [u.arms for u in first.units] == [u.arms for u in again.units]
    assert len(first.units) == spec.sample.n_units
    other = population.draw(
        dirs, spec_for(datasets=[bp_dataset], origins=["imported_fen"], parameters=LOOSE, seed=99)
    )
    assert [u.position_id for u in other.units] != [u.position_id for u in first.units]
    assert len({u.group_id for u in first.units}) == len(first.units)
    preview = population.draw(dirs, spec, limit=5)
    assert [u.arms for u in preview.units] == [u.arms for u in first.units[:5]]
    capped = population.draw(dirs, spec, max_candidates=3)
    assert capped.examined == 3 and not capped.exhausted


# ------------------------------------------------------------------ lock, verify, versions


def test_lock_stores_units_and_verify_reproduces_them(lab: dict[str, Any], bp_dataset: str) -> None:
    experiment_id = locked(lab, bp_dataset)
    with session_scope(lab["factory"]) as session:
        record = session.get(ExperimentRecord, experiment_id)
        assert record is not None
        assert (record.status, record.unit_count) == ("locked", 30)
        assert record.spec_sha256 == spec_sha256(service.stored_spec(record))
        stored = service.stored_units(session, experiment_id)
        assert len(stored) == 90  # three arms per unit
        assert {arm for _, arm, _ in stored} == {"BB", "BN", "NN"}
        report = service.verify_experiment(session, lab["settings"], record, None)
    assert report["verified"] is True
    assert report["units_redrawn"] == 30


def test_locked_experiments_cannot_be_changed(lab: dict[str, Any], bp_dataset: str) -> None:
    experiment_id = locked(lab, bp_dataset)
    with session_scope(lab["factory"]) as session:
        record = session.get(ExperimentRecord, experiment_id)
        assert record is not None
        with pytest.raises(ExperimentLockedError):
            service.update_draft(session, record, json.loads(record.spec_json))
    with pytest.raises(ExperimentLockedError), session_scope(lab["factory"]) as session:
        record = session.get(ExperimentRecord, experiment_id)
        assert record is not None
        record.title = "changed"
        session.flush()
    with pytest.raises(ExperimentLockedError), session_scope(lab["factory"]) as session:
        row = session.scalars(select(ExperimentPositionRecord)).first()
        assert row is not None
        row.fen = "8/8/8/8/8/8/8/K6k w - - 0 1"
        session.flush()
    # Raw SQL, bypassing the ORM, is stopped by the database triggers.
    db = sqlite3.connect(lab["settings"].db_path)
    try:
        for statement in (
            f"UPDATE experiments SET spec_json = '{{}}' WHERE id = '{experiment_id}'",
            "UPDATE experiment_positions SET fen = 'x'",
            f"INSERT INTO experiment_positions (experiment_id, pair_id, arm, position_id, fen, group_id, "
            f"origin, features_json) VALUES ('{experiment_id}', 'U99999', 'BB', 'p', 'f', 'g', 'o', '{{}}')",
        ):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(statement)
    finally:
        db.close()


def test_verify_notices_tampering(lab: dict[str, Any], bp_dataset: str) -> None:
    experiment_id = locked(lab, bp_dataset)
    db = sqlite3.connect(lab["settings"].db_path)
    db.execute("DROP TRIGGER experiment_positions_are_immutable")
    db.execute("UPDATE experiment_positions SET fen = '8/8/8/8/8/8/8/K6k w - - 0 1' WHERE id = 1")
    db.commit()
    db.close()
    with session_scope(lab["factory"]) as session:
        record = session.get(ExperimentRecord, experiment_id)
        assert record is not None
        report = service.verify_experiment(session, lab["settings"], record, None)
    assert report["hash_matches"] is True
    assert report["positions_match"] is False
    assert report["verified"] is False
    assert report["first_difference"] is not None


def test_lock_refuses_too_few_units_and_writes_nothing(
    lab: dict[str, Any], bp_dataset: str
) -> None:
    with session_scope(lab["factory"]) as session:
        record = make_draft(session, lab, bp_dataset, n_units=20_000)
        experiment_id = record.id
    with (
        pytest.raises(service.ExperimentError, match="valid units"),
        session_scope(lab["factory"]) as session,
    ):
        record = session.get(ExperimentRecord, experiment_id)
        assert record is not None
        service.lock_experiment(session, lab["settings"], record, None, None)
    with session_scope(lab["factory"]) as session:
        record = session.get(ExperimentRecord, experiment_id)
        assert record is not None and record.status == "draft"
        assert session.scalars(select(ExperimentPositionRecord)).all() == []


@pytest.mark.parametrize(
    ("profile_kw", "message"),
    [
        ({"name": "timed", "limit_type": "time"}, "not reproducible"),
        ({"name": "unchecked", "determinism": None}, "determinism check"),
        ({"name": "failed", "determinism": False}, "determinism check"),
    ],
)
def test_lock_needs_a_checked_reproducible_profile(
    lab: dict[str, Any], bp_dataset: str, profile_kw: dict[str, Any], message: str
) -> None:
    profile = reproducible_profile(
        lab["factory"], lab["settings"], lab["engine_path"], **profile_kw
    )
    with session_scope(lab["factory"]) as session:
        record = make_draft(session, lab, bp_dataset, engine_profile_id=profile)
        with pytest.raises(service.ExperimentError, match=message):
            service.lock_experiment(session, lab["settings"], record, None, None)


def test_versions_and_history(lab: dict[str, Any], bp_dataset: str) -> None:
    v1 = locked(lab, bp_dataset)
    with session_scope(lab["factory"]) as session:
        record = session.get(ExperimentRecord, v1)
        assert record is not None
        with pytest.raises(service.ExperimentError, match="edit the draft"):
            service.new_version(session, make_draft(session, lab, bp_dataset))
        draft = service.new_version(session, record)
        assert (draft.id, draft.parent_version_id, draft.status) == ("MYTH-0001.v2", v1, "draft")
        with pytest.raises(service.ExperimentError, match="already an open draft"):
            service.new_version(session, record)
        data = json.loads(draft.spec_json)
        data["decision"]["rope"] = [-0.03, 0.03]
        service.update_draft(session, draft, data)
        changed_id = draft.hypothesis_id
        with pytest.raises(service.ExperimentError, match="hypothesis_id"):
            service.update_draft(session, draft, {**data, "hypothesis_id": "MYTH-0042"})
    with session_scope(lab["factory"]) as session:
        draft = session.get(ExperimentRecord, "MYTH-0001.v2")
        assert draft is not None
        service.lock_experiment(session, lab["settings"], draft, None, None)
        versions = session.scalars(
            select(ExperimentRecord)
            .where(ExperimentRecord.hypothesis_id == changed_id)
            .order_by(ExperimentRecord.version)
        ).all()
        assert [(v.id, v.status) for v in versions] == [
            ("MYTH-0001.v1", "locked"),
            ("MYTH-0001.v2", "locked"),
        ]
        assert versions[0].spec_sha256 != versions[1].spec_sha256


def test_drafts_can_be_removed_but_locked_experiments_stay(
    lab: dict[str, Any], bp_dataset: str
) -> None:
    experiment_id = locked(lab, bp_dataset)
    with session_scope(lab["factory"]) as session:
        draft = make_draft(session, lab, bp_dataset)
        service.remove_draft(session, draft)
        record = session.get(ExperimentRecord, experiment_id)
        assert record is not None
        with pytest.raises(ExperimentLockedError):
            service.remove_draft(session, record)


def test_datasets_used_by_locked_experiments_cannot_be_removed(
    lab: dict[str, Any], bp_dataset: str
) -> None:
    experiment_id = locked(lab, bp_dataset)
    with pytest.raises(DatasetError, match=experiment_id), session_scope(lab["factory"]) as session:
        remove_dataset(session, lab["settings"], bp_dataset)


def test_purge_owner_removes_every_version(lab: dict[str, Any], bp_dataset: str) -> None:
    v1 = locked(lab, bp_dataset)
    with session_scope(lab["factory"]) as session:
        record = session.get(ExperimentRecord, v1)
        assert record is not None
        service.new_version(session, record)
    with session_scope(lab["factory"]) as session:
        assert service.purge_owner(session, "local") == 2
    with session_scope(lab["factory"]) as session:
        assert session.scalars(select(ExperimentRecord)).all() == []
        assert session.execute(text("SELECT COUNT(*) FROM experiment_positions")).scalar() == 0
