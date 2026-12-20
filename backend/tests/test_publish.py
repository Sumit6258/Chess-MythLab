# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""``mythlab publish``: the public site's static research catalogue.

What may be published is the point of these tests: only the lab's own or
curated datasets with a recorded source and licence, only locked
experiments with their datasets, never paths or account data, and never
any result that was not measured.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from mythlab.cli import main
from mythlab.compiler import service
from mythlab.database import make_engine, make_session_factory, session_scope, upgrade_database
from mythlab.database.models import DatasetRecord
from mythlab.publish import PublishError, plan_publication, write_publication
from mythlab.storage import init_data_dir
from tests.compiler_fixtures import bishop_pair_fens, build_fen_dataset, reproducible_profile
from tests.conftest import make_settings

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake engine wrapper is a shell script"
)

PROVENANCE = {
    "source_name": "Constructed test positions",
    "licence": "CC0-1.0",
    "source_url": "https://example.org/positions",
    "processing": "Bishop pair positions written for the test suite.",
}
LOOSE = {"openness": "any", "phase": "any", "quiet": False, "eval_window_cp": "none"}


@pytest.fixture
def lab(tmp_path: Path, fake_engine: Callable[..., Path]) -> Iterator[dict[str, Any]]:
    settings = make_settings(tmp_path, stockfish_path=fake_engine())
    init_data_dir(settings, allow_same_device=True)
    upgrade_database(settings)
    factory = make_session_factory(make_engine(settings))
    profile = reproducible_profile(factory, settings, fake_engine())
    dataset = build_fen_dataset(factory, settings, bishop_pair_fens(300))
    set_provenance(factory, dataset, PROVENANCE)
    yield {
        "settings": settings,
        "factory": factory,
        "profile": profile,
        "dataset": dataset,
        "out": tmp_path / "site",
    }


def set_provenance(
    factory: Any, dataset_id: str, provenance: dict[str, Any] | None, **fields: Any
) -> None:
    with session_scope(factory) as session:
        record = session.get(DatasetRecord, dataset_id)
        assert record is not None
        record.provenance_json = json.dumps(provenance) if provenance is not None else None
        for key, value in fields.items():
            setattr(record, key, value)


def experiment(lab: dict[str, Any], *, lock: bool = True, datasets: list[str] | None = None) -> str:
    with session_scope(lab["factory"]) as session:
        record = service.create_experiment(
            session,
            owner_id="local",
            template_id="minor_piece_pair_substitution",
            template_version=None,
            parameters=LOOSE,
            title=None,
            question="Is the bishop pair better than two knights?",
            datasets=datasets or [lab["dataset"]],
            engine_profile_id=lab["profile"],
            n_units=30,
            seed=1,
            origins=["imported_fen"],
        )
        if lock:
            service.lock_experiment(session, lab["settings"], record, None, None)
        return record.id


def publish(lab: dict[str, Any], datasets: list[str], experiments: list[str], **kw: Any) -> Any:
    with lab["factory"]() as session:
        plan = plan_publication(session, lab["settings"], lab["out"], datasets, experiments, **kw)
    write_publication(lab["out"], plan)
    return plan


def read(lab: dict[str, Any], name: str = "catalogue.json") -> Any:
    return json.loads((lab["out"] / name).read_text(encoding="utf-8"))


def test_publishes_a_documented_dataset_and_a_locked_experiment(lab: dict[str, Any]) -> None:
    exp_id = experiment(lab)
    publish(lab, [lab["dataset"]], [exp_id])

    catalogue = read(lab)
    assert catalogue["format"] == "chess-mythlab-research-catalogue"
    assert catalogue["format_version"] == 1
    (dataset,) = catalogue["datasets"]
    assert dataset["id"] == lab["dataset"]
    assert dataset["origin_type"] == "imported_positions"
    assert dataset["source"] == "Constructed test positions"
    assert dataset["licence"] == "CC0-1.0"
    assert dataset["position_count"] == 300
    assert dataset["game_count"] is None
    assert len(dataset["input_sha256"]) == 64

    (summary,) = catalogue["experiments"]
    assert summary["report"] == f"experiments/{exp_id}.json"
    assert summary["status"] == "awaiting_evaluation"

    report = read(lab, summary["report"])
    assert report["status"] == "awaiting_evaluation"
    assert report["results"] is None, "no evidence is published before it is measured"
    assert report["unit_count"] == 30
    assert {a["id"] for a in report["arms"]} == {"BB", "BN", "NN"}
    assert len(report["positions"]) == 30 * 3
    assert report["spec_sha256"]
    assert (lab["out"] / "catalogue.json").stat().st_mode & 0o777 == 0o644


def evaluate(lab: dict[str, Any], exp_id: str) -> None:
    """Run and analyse an experiment with the fake engine (fewer replicates for speed)."""
    from mythlab.database.models import ExperimentRecord
    from mythlab.evidence.service import store_analysis
    from mythlab.jobs import run_job_now
    from mythlab.simulation.runs import start_run

    with session_scope(lab["factory"]) as session:
        record = session.get(ExperimentRecord, exp_id)
        assert record is not None
        _, job = start_run(session, record)
        job_id = job.id
    assert run_job_now(lab["settings"], job_id, log=lambda _m: None) == "completed"
    with session_scope(lab["factory"]) as session:
        record = session.get(ExperimentRecord, exp_id)
        assert record is not None
        store_analysis(session, record, replicates=300)


def test_an_analysed_experiment_is_published_with_its_evidence(lab: dict[str, Any]) -> None:
    exp_id = experiment(lab)
    evaluate(lab, exp_id)
    publish(lab, [lab["dataset"]], [exp_id])
    (summary,) = read(lab)["experiments"]
    report = read(lab, summary["report"])
    assert report["format_version"] == 2
    assert report["status"] == summary["status"] == "evaluated"
    results = report["results"]
    assert summary["classification"] == results["classification"]
    assert summary["label"] == results["label"]
    assert summary["further_investigation"] == results["further_investigation"]["flag"]
    assert results["n_units"] == 30 and results["evidence_level"] == "E1"
    assert [c["id"] for c in results["contrasts"]] == ["C1", "C2"]
    assert results["conditions"]["evaluator"]["engine"] == "FakeFish 1.0"
    assert results["conditions"]["evaluator"]["options_sent"] == {
        "Threads": 1,
        "Hash": 16,
        "UCI_ShowWDL": True,
    }
    assert report["method"]["bootstrap"]["replicates"] == 300
    assert report["analysis"]["id"].startswith("ana_")
    assert "experiment" not in report["method"]  # internal cross-reference, not published


def test_published_evidence_is_allow_listed(lab: dict[str, Any]) -> None:
    from mythlab.database.models import AnalysisRecord

    exp_id = experiment(lab)
    evaluate(lab, exp_id)
    with session_scope(lab["factory"]) as session:
        record = session.query(AnalysisRecord).one()
        results = json.loads(record.results_json)
        results["internal_note"] = "never published"
        results["contrasts"][0]["raw_values"] = [0.1, 0.2]
        results["conditions"]["evaluator"]["options_sent"] = {
            "Threads": 1,
            "SyzygyPath": "/Volumes/CHESSLAB/tb",
            "EvalFile": "nn.nnue",
            "Style": "Solid",
            "Weird": "a/b",
        }
        results["conditions"]["evaluator"]["binary_path"] = "/usr/local/bin/stockfish"
        record.results_json = json.dumps(results)
    publish(lab, [lab["dataset"]], [exp_id])
    text = (lab["out"] / f"experiments/{exp_id}.json").read_text()
    report = json.loads(text)
    for secret in (
        "internal_note",
        "raw_values",
        "SyzygyPath",
        "CHESSLAB",
        "EvalFile",
        "binary_path",
        "a/b",
    ):
        assert secret not in text
    assert report["results"]["conditions"]["evaluator"]["options_sent"] == {
        "Threads": 1,
        "Style": "Solid",
    }


def test_published_files_hold_no_paths_or_internal_ids(lab: dict[str, Any]) -> None:
    exp_id = experiment(lab)
    publish(lab, [lab["dataset"]], [exp_id])
    text = (lab["out"] / "catalogue.json").read_text() + (
        lab["out"] / f"experiments/{exp_id}.json"
    ).read_text()
    settings = lab["settings"]
    private = (str(settings.data_dir), str(settings.db_path), lab["profile"], "relpath", "owner_id")
    for secret in private:
        assert secret not in text


def test_first_publication_date_is_kept_and_output_is_repeatable(lab: dict[str, Any]) -> None:
    exp_id = experiment(lab)
    publish(lab, [lab["dataset"]], [exp_id])
    first = read(lab)
    first_report = read(lab, f"experiments/{exp_id}.json")
    publish(lab, [lab["dataset"]], [exp_id])
    second = read(lab)
    assert second["datasets"][0]["published_at"] == first["datasets"][0]["published_at"]
    assert second["experiments"][0]["published_at"] == first["experiments"][0]["published_at"]
    assert read(lab, f"experiments/{exp_id}.json")["published_at"] == first_report["published_at"]
    first.pop("generated_at")
    second.pop("generated_at")
    assert first == second


def test_unlisted_reports_are_removed_and_other_files_are_left_alone(lab: dict[str, Any]) -> None:
    exp_id = experiment(lab)
    publish(lab, [lab["dataset"]], [exp_id])
    keep = lab["out"] / "experiments" / "README.txt"
    keep.write_text("not a report")
    plan = publish(lab, [], [])
    assert plan.removed_reports == [f"{exp_id}.json"]
    assert not (lab["out"] / f"experiments/{exp_id}.json").exists()
    assert keep.exists()
    assert read(lab)["experiments"] == [] and read(lab)["datasets"] == []


def test_user_owned_datasets_are_never_published(lab: dict[str, Any]) -> None:
    set_provenance(lab["factory"], lab["dataset"], PROVENANCE, owner_id="u_someone")
    with pytest.raises(PublishError, match="user account"):
        publish(lab, [lab["dataset"]], [])


def test_datasets_without_source_and_licence_are_refused(lab: dict[str, Any]) -> None:
    set_provenance(lab["factory"], lab["dataset"], None)
    with pytest.raises(PublishError, match="source and licence"):
        publish(lab, [lab["dataset"]], [])


def test_datasets_not_cleared_for_redistribution_are_refused(lab: dict[str, Any]) -> None:
    from mythlab.sources.provenance import CHESSCOM_LICENCE

    imported = {
        **PROVENANCE,
        "source_name": "Chess.com Published-Data API",
        "licence": CHESSCOM_LICENCE,
    }
    set_provenance(lab["factory"], lab["dataset"], imported)
    with pytest.raises(PublishError, match="no licence to redistribute"):
        publish(lab, [lab["dataset"]], [])
    # An experiment over that dataset cannot be published either.
    exp = experiment(lab)
    with pytest.raises(PublishError):
        publish(lab, [lab["dataset"]], [exp])


def test_synthetic_datasets_need_explicit_permission(lab: dict[str, Any]) -> None:
    set_provenance(lab["factory"], lab["dataset"], None, kind="random")
    with pytest.raises(PublishError, match="--allow-synthetic"):
        publish(lab, [lab["dataset"]], [])
    publish(lab, [lab["dataset"]], [], allow_synthetic=True)
    (dataset,) = read(lab)["datasets"]
    assert dataset["origin_type"] == "synthetic"
    assert dataset["licence"] is None, "a licence is never invented"


def test_draft_experiments_are_refused(lab: dict[str, Any]) -> None:
    exp_id = experiment(lab, lock=False)
    with pytest.raises(PublishError, match="only locked experiments"):
        publish(lab, [lab["dataset"]], [exp_id])


def test_an_experiment_needs_its_datasets_published(lab: dict[str, Any]) -> None:
    exp_id = experiment(lab)
    with pytest.raises(PublishError, match="publish them with it"):
        publish(lab, [], [exp_id])


def test_path_like_text_is_refused(lab: dict[str, Any]) -> None:
    set_provenance(
        lab["factory"],
        lab["dataset"],
        {**PROVENANCE, "notes": "Read from /home/sumit/games/all.pgn"},
    )
    with pytest.raises(PublishError, match="file-system path"):
        publish(lab, [lab["dataset"]], [])
    assert not (lab["out"] / "catalogue.json").exists(), (
        "nothing is written when the plan is refused"
    )


def test_refuses_to_overwrite_a_file_that_is_not_a_catalogue(lab: dict[str, Any]) -> None:
    lab["out"].mkdir()
    (lab["out"] / "catalogue.json").write_text('{"something": "else"}')
    with pytest.raises(PublishError, match="not a Chess MythLab research catalogue"):
        publish(lab, [lab["dataset"]], [])


def test_cli_dry_run_writes_nothing(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(
        ["publish", "--output", str(lab["out"]), "--dataset", lab["dataset"], "--dry-run"],
        lab["settings"],
    )
    assert code == 0
    assert "Dry run" in capsys.readouterr().out
    assert not lab["out"].exists()


def test_cli_reports_refusals_as_errors(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    exp_id = experiment(lab, lock=False)
    code = main(
        [
            "publish",
            "--output",
            str(lab["out"]),
            "--dataset",
            lab["dataset"],
            "--experiment",
            exp_id,
        ],
        lab["settings"],
    )
    assert code == 1
    assert "only locked experiments" in capsys.readouterr().err
