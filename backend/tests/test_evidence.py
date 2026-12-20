# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Evidence Engine: statistics, the decision rule, and analyses of real runs.

Reference values marked "SciPy" were computed once with SciPy 1.18.1 and
NumPy outside this repository; neither is a dependency of Chess MythLab.
"""

from __future__ import annotations

import json
import math
import random
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from mythlab.compiler.templates import build_spec, get_template
from mythlab.database import make_engine, make_session_factory, session_scope, upgrade_database
from mythlab.database.models import AnalysisRecord, ExperimentRecord
from mythlab.evidence import analysis as an
from mythlab.evidence import classify as cls
from mythlab.evidence import service as evidence
from mythlab.evidence import stats
from mythlab.jobs import run_job_now
from mythlab.simulation import runs as run_service
from mythlab.storage import init_data_dir
from tests.compiler_fixtures import bishop_pair_fens, build_fen_dataset, reproducible_profile
from tests.conftest import make_settings
from tests.test_compiler import locked

# ---------------------------------------------------------------- statistics


@pytest.mark.parametrize(
    ("values", "statistic", "p"),
    [
        # SciPy: wilcoxon(d, method="exact")
        ([0.12, -0.05, 0.31, 0.07, -0.02, 0.19, 0.04, 0.11, -0.08, 0.15], 9.0, 0.064453125),
        # SciPy: wilcoxon(d, method="asymptotic"): a zero and tied ranks
        (
            [0.1, 0.1, -0.1, 0.2, 0.0, 0.3, -0.2, 0.1, 0.4, -0.3, 0.2, 0.5],
            17.0,
            0.15179069827224198,
        ),
        # SciPy: wilcoxon(d) for 80 values with ties (asymptotic)
        (
            [round(math.sin(i * 1.7) * 0.1 + 0.01 * (i % 7), 4) for i in range(1, 81)],
            935.5,
            0.0010268560406818323,
        ),
    ],
    ids=["exact", "ties_and_zero", "large"],
)
def test_wilcoxon_matches_scipy(values: list[float], statistic: float, p: float) -> None:
    result = stats.wilcoxon(values)
    assert result["statistic"] == pytest.approx(statistic)
    assert result["p"] == pytest.approx(p, rel=1e-9)


def test_percentile_matches_numpy_linear_interpolation() -> None:
    values = [0.0, 0.1, 0.25, 0.4, 1.0]
    # NumPy: np.percentile(values, [2.5, 50, 97.5])
    assert [stats.percentile(values, q) for q in (0.025, 0.5, 0.975)] == pytest.approx(
        [0.01, 0.25, 0.94]
    )


def test_holm_adjustment() -> None:
    # Worked by hand: sorted 0.005, 0.01, 0.03, 0.04 times 4, 3, 2, 1, then made monotone.
    assert stats.holm([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.03, 0.06, 0.06, 0.02])
    assert stats.holm([0.5, 0.9]) == pytest.approx([1.0, 1.0])


def test_exact_sign_flip_test() -> None:
    # Three positive differences: only "all plus" and "all minus" reach |mean| = 2.
    result = stats.sign_flip_test(stats.Groups.of([1.0, 2.0, 3.0]), 100, random.Random(0))
    assert result == {"p": 0.25, "method": "exact", "replicates": 8}
    balanced = stats.sign_flip_test(stats.Groups.of([1.0, -1.0]), 100, random.Random(0))
    assert balanced["p"] == 1.0


def test_monte_carlo_sign_flip_rejects_a_clear_effect() -> None:
    values = [0.05 + 0.01 * (i % 5) for i in range(40)]
    result = stats.sign_flip_test(stats.Groups.of(values), 2000, random.Random(1))
    assert result["method"] == "monte_carlo"
    assert result["p"] == pytest.approx(1 / 2001)


def test_bootstrap_resamples_whole_games() -> None:
    groups = stats.Groups.of([1, 1, 1, 1, 0], ["a", "a", "a", "a", "b"])
    means = set(stats.bootstrap_means(groups, 500, random.Random(3)))
    assert means <= {0.0, 0.8, 1.0}  # aa, ab, bb; never a mix of single units


def test_constant_differences_give_a_point_interval() -> None:
    groups = stats.Groups.of([0.03] * 20)
    low, high = stats.bootstrap_interval(groups, 0.95, 200, random.Random(0))
    assert (low, high) == pytest.approx((0.03, 0.03))
    posterior = stats.bayesian_bootstrap(groups, 0.95, 200, random.Random(0), (-0.02, 0.02))
    assert posterior["low"] == pytest.approx(0.03) and posterior["high"] == pytest.approx(0.03)
    assert posterior["p_above_rope"] == 1.0


def test_same_seed_same_numbers() -> None:
    groups = stats.Groups.of([random.Random(i).gauss(0, 1) for i in range(60)])
    a = stats.bootstrap_interval(groups, 0.95, 500, random.Random("7:C1:bootstrap"))
    b = stats.bootstrap_interval(groups, 0.95, 500, random.Random("7:C1:bootstrap"))
    assert a == b


def test_bootstrap_interval_covers_the_true_mean_about_95_percent_of_the_time() -> None:
    rng = random.Random(2026)
    covered = 0
    trials = 200
    for i in range(trials):
        values = [rng.gauss(0.1, 1.0) for _ in range(80)]
        low, high = stats.bootstrap_interval(stats.Groups.of(values), 0.95, 600, random.Random(i))
        covered += low <= 0.1 <= high
    assert 0.89 <= covered / trials <= 0.99


def test_histogram_and_describe() -> None:
    values = [-0.03, -0.01, 0.0, 0.01, 0.015, 0.05]
    d = stats.describe(values)
    assert d["n"] == 6 and d["median"] == pytest.approx(0.005)
    h = d["histogram"]
    assert isinstance(h, dict) and sum(h["counts"]) == 6
    assert h["width"] == 0.02 and h["start"] == pytest.approx(-0.04)


# ---------------------------------------------------------------- the decision rule

ROPE = (-0.02, 0.02)


@pytest.mark.parametrize(
    ("interval", "direction", "expected"),
    [
        ((0.03, 0.08), "greater", cls.SUPPORTED),
        ((-0.08, -0.03), "greater", cls.CONTRADICTED),
        ((-0.01, 0.015), "greater", cls.NO_DIFFERENCE),
        ((0.01, 0.05), "greater", cls.INCONCLUSIVE),
        ((-0.08, -0.03), "less", cls.SUPPORTED),
        ((0.03, 0.08), "less", cls.CONTRADICTED),
        ((0.03, 0.08), "two_sided", cls.SUPPORTED),
        ((-0.08, -0.03), "two_sided", cls.SUPPORTED),
        ((-0.01, 0.01), "two_sided", cls.NO_DIFFERENCE),
        ((-0.05, 0.05), "two_sided", cls.INCONCLUSIVE),
        ((-0.02, 0.02), "greater", cls.NO_DIFFERENCE),  # the boundary belongs to the ROPE
    ],
)
def test_interval_classification(
    interval: tuple[float, float], direction: Any, expected: str
) -> None:
    assert cls.classify_interval(*interval, ROPE, direction) == expected


def test_insufficient_samples_overrides_everything() -> None:
    common: dict[str, Any] = {
        "confidence": (0.05, 0.09),
        "credible": (0.05, 0.09),
        "rope": ROPE,
        "direction": "greater",
    }
    few = cls.decide(n=150, min_units=200, rejected_share=0.1, **common)
    assert few["classification"] == cls.INSUFFICIENT
    assert "below the pre-registered minimum of 200" in str(few["reasons"])
    rejected = cls.decide(n=300, min_units=200, rejected_share=0.31, **common)
    assert rejected["classification"] == cls.INSUFFICIENT
    assert cls.decide(n=300, min_units=200, rejected_share=0.3, **common)["classification"] == (
        cls.SUPPORTED
    )


def test_intervals_must_agree_for_a_firm_classification() -> None:
    result = cls.decide(
        n=300,
        min_units=200,
        rejected_share=0.0,
        confidence=(0.021, 0.06),
        credible=(0.019, 0.06),
        rope=ROPE,
        direction="greater",
    )
    assert result["classification"] == cls.INCONCLUSIVE
    assert "needs both" in str(result["reasons"])


def test_rejected_share_counts_validation_failures_only() -> None:
    rejected = {"group_limit": 500, "not_applicable": 900, "illegal": 20, "hanging": 30}
    assert cls.validation_rejected_share(rejected, 200) == pytest.approx(50 / 250)


def test_labels_never_use_absolute_words() -> None:
    text = " ".join(cls.LABELS.values()).lower() + cls.FURTHER_INVESTIGATION.lower()
    for word in ("true", "false", "proven", "debunked"):
        assert word not in text.split()


# ---------------------------------------------------------------- simulated experiments

SPEC_VALUES: dict[str, Any] = {
    "hypothesis_id": "MYTH-0001",
    "title": None,
    "question": "q",
    "datasets": ["ds_x"],
    "engine_profile_id": "prof_x",
    "seed": 11,
}
PARAMS = {"openness": "any", "phase": "any", "quiet": False, "eval_window_cp": "none"}


def sim_spec(n_units: int = 200, **params: Any) -> Any:
    return build_spec(
        get_template("minor_piece_pair_substitution"),
        {**PARAMS, **params},
        n_units=n_units,
        **SPEC_VALUES,
    )


def sim_units(
    n: int, effect: float, sd: float, rng: random.Random, *, synergy: float = 0.0
) -> list[an.Unit]:
    """BB, BN and NN scores with E(BB) - E(NN) = effect plus noise, two units per game."""
    units = []
    for i in range(n):
        nn = 0.5 + rng.gauss(0, 0.05)
        bb = nn + effect + rng.gauss(0, sd)
        bn = (bb + nn) / 2 - synergy / 2 + rng.gauss(0, sd / 4)
        units.append(
            an.Unit(
                pair_id=f"U{i:05d}",
                group_id=f"game{i // 2}",
                scores={"BB": bb, "BN": bn, "NN": nn},
                cps={"BB": 20, "BN": 10, "NN": 0},
                fens={"BB": "bb", "BN": "bn", "NN": "nn"},
                features={
                    "material_signature": "KBB-KBN" if i % 3 else "KQBB-KQBN",
                    "phase": (i % 10) / 10,
                    "openness_index": ((i * 7) % 10) / 10,
                },
            )
        )
    return units


LOCK = {"rejected": {"illegal": 5}, "units_drawn": 200}


@pytest.mark.parametrize(
    ("effect", "expected", "minimum_rate"),
    [
        (0.0, cls.NO_DIFFERENCE, 0.95),  # zero effect
        (0.008, cls.NO_DIFFERENCE, 0.90),  # an effect inside the ROPE
        (0.06, cls.SUPPORTED, 0.98),  # clearly positive
        (-0.06, cls.CONTRADICTED, 0.98),  # clearly negative
        (0.02, cls.INCONCLUSIVE, 0.80),  # on the ROPE boundary
    ],
    ids=["zero", "inside_rope", "positive", "negative", "boundary"],
)
def test_known_effects_give_the_expected_classifications(
    effect: float, expected: str, minimum_rate: float
) -> None:
    """The roadmap's exit criterion for the Evidence Engine."""
    spec = sim_spec()
    rng = random.Random(f"sim:{effect}")
    outcomes: Counter[str] = Counter()
    runs = 40
    for _ in range(runs):
        units = sim_units(200, effect, 0.05, rng)
        result = an.analyse(spec, units, LOCK, expected_units=200, replicates=800)
        outcomes[result["classification"]] += 1
    assert outcomes[expected] / runs >= minimum_rate, outcomes
    if effect == 0.0:
        assert outcomes[cls.SUPPORTED] == 0 and outcomes[cls.CONTRADICTED] == 0


def test_too_few_units_is_insufficient() -> None:
    spec = sim_spec(n_units=200)
    units = sim_units(150, 0.06, 0.05, random.Random(1))
    result = an.analyse(spec, units, LOCK, expected_units=200, replicates=300)
    assert result["classification"] == cls.INSUFFICIENT
    assert "50 units lack an evaluation" in " ".join(result["notes"])


def test_report_contents_for_the_bishop_pair_template() -> None:
    spec = sim_spec()
    units = sim_units(200, 0.05, 0.05, random.Random(5), synergy=0.04)
    result = an.analyse(spec, units, LOCK, expected_units=200, replicates=500)
    c1, c2 = result["contrasts"]
    assert c1["id"] == "C1" and c1["primary"] and c1["weights"] == {"BB": 1, "NN": -1}
    assert c2["id"] == "C2" and c2["weights"] == {"BB": 1, "BN": -2, "NN": 1}
    assert c2["decision"]["classification"] == cls.SUPPORTED  # positive synergy built in
    # Secondary decisions are widened for C2 plus three openness and three phase bands.
    assert result["secondary_interval_level"] == pytest.approx(1 - 0.05 / 7)
    assert c2["interval_level"] == pytest.approx(1 - 0.05 / 7)
    assert set(result["subgroups"]) == {"openness_band", "phase_band"}
    cells = result["subgroups"]["phase_band"]
    assert [c["band"] for c in cells] == ["endgame", "reduced", "full"]
    assert sum(c["n"] for c in cells) == 200
    assert all("p_adjusted" in c for c in cells)
    assert c1["p_adjusted"] >= c1["sign_flip"]["p"]
    assert c1["mean_score_cp_difference"] == pytest.approx(20.0)
    assert [a["id"] for a in result["arms"]] == ["BB", "BN", "NN"]
    assert result["sensitivity"]["budget"]["status"] == "not_run"
    assert result["sensitivity"]["openness_thresholds"]["applies"] is False
    json.dumps(result)  # JSON-ready


def test_counterexamples_are_against_the_direction_one_per_game_and_varied() -> None:
    spec = sim_spec()
    units = sim_units(200, 0.0, 0.08, random.Random(9))
    result = an.analyse(spec, units, LOCK, expected_units=200, replicates=200)
    examples = result["counterexamples"]
    assert 0 < len(examples) <= an.MAX_COUNTEREXAMPLES
    by_id = {u.pair_id: u for u in units}
    assert all(e["difference"] < -0.02 for e in examples)
    assert len({by_id[e["pair_id"]].group_id for e in examples}) == len(examples)
    assert len({e["material_signature"] for e in examples}) == 2
    assert [abs(e["difference"]) for e in examples] == sorted(
        (abs(e["difference"]) for e in examples), reverse=True
    )
    assert set(examples[0]["arms"]) == {"BB", "NN"}


def test_opposite_subgroups_raise_the_further_investigation_flag() -> None:
    spec = sim_spec(n_units=400)
    rng = random.Random(4)
    units = sim_units(400, 0.0, 0.01, rng)
    for unit in units:  # strongly positive in open positions, negative in closed ones
        o = unit.features["openness_index"]
        shift = 0.08 if o >= 0.6 else -0.08 if o < 0.35 else 0.0
        unit.scores["BB"] += shift
    result = an.analyse(
        spec, units, {"rejected": {}, "units_drawn": 400}, expected_units=400, replicates=400
    )
    assert result["further_investigation"]["flag"] is True
    assert "opposite classifications" in result["further_investigation"]["reasons"][0]


def test_budget_sensitivity_disagreement_is_flagged() -> None:
    spec = sim_spec()
    units = sim_units(200, 0.06, 0.03, random.Random(2))
    deeper = [
        an.Unit(
            u.pair_id,
            u.group_id,
            {**u.scores, "BB": u.scores["NN"]},
            u.cps,
            u.mates,
            u.fens,
            u.features,
        )
        for u in units
    ]
    result = an.analyse(
        spec, units, LOCK, expected_units=200, sensitivity_units=deeper, replicates=300
    )
    budget = result["sensitivity"]["budget"]
    assert budget["status"] == "run" and budget["agrees"] is False
    assert result["classification"] == cls.SUPPORTED
    assert "four times the node budget" in result["further_investigation"]["reasons"][0]


def test_evaluation_window_keeps_balanced_originals_only() -> None:
    spec = sim_spec(eval_window_cp=100)
    units = sim_units(200, 0.06, 0.03, random.Random(3))
    for i, unit in enumerate(units):
        unit.cps["BB"] = 150 if i % 4 == 0 else -60
        unit.mates["BB"] = 3 if i == 1 else None
    result = an.analyse(spec, units, LOCK, expected_units=200, replicates=200)
    assert result["evaluation_filter"] == {
        "applied": True,
        "abs_eval_cp_max": 100,
        "units_before": 200,
        "excluded": 51,
    }
    assert result["n_units"] == 149
    assert result["classification"] == cls.INSUFFICIENT  # 149 kept, 200 required


def test_detectable_but_negligible_note() -> None:
    spec = sim_spec(n_units=400)
    units = sim_units(400, 0.006, 0.01, random.Random(8))
    result = an.analyse(
        spec, units, {"rejected": {}, "units_drawn": 400}, expected_units=400, replicates=400
    )
    assert result["classification"] == cls.NO_DIFFERENCE
    assert any("practically negligible" in note for note in result["notes"])


def test_analysis_is_reproducible() -> None:
    spec = sim_spec()
    units = sim_units(200, 0.03, 0.05, random.Random(6))
    first = an.analyse(spec, units, LOCK, expected_units=200, replicates=300)
    second = an.analyse(spec, units, LOCK, expected_units=200, replicates=300)
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


# ---------------------------------------------------------------- with real runs

pytestmark_engine = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake engine wrapper is a shell script"
)


@pytest.fixture
def evaluated(tmp_path: Path, fake_engine: Callable[..., Path]) -> Iterator[dict[str, Any]]:
    settings = make_settings(tmp_path, stockfish_path=fake_engine())
    init_data_dir(settings, allow_same_device=True)
    upgrade_database(settings)
    factory = make_session_factory(make_engine(settings))
    lab: dict[str, Any] = {"settings": settings, "factory": factory, "engine_path": fake_engine()}
    lab["profile"] = reproducible_profile(factory, settings, fake_engine())
    lab["dataset"] = build_fen_dataset(factory, settings, bishop_pair_fens(300))
    lab["experiment"] = locked(lab, lab["dataset"], n_units=24)
    with session_scope(factory) as session:
        record = session.get(ExperimentRecord, lab["experiment"])
        assert record is not None
        _, job = run_service.start_run(session, record)
        job_id = job.id
    assert run_job_now(settings, job_id, log=lambda _m: None) == "completed"
    yield lab


@pytestmark_engine
def test_analysis_of_a_run_is_stored_and_reproduced_exactly(evaluated: dict[str, Any]) -> None:
    factory = evaluated["factory"]
    with session_scope(factory) as session:
        record = session.get(ExperimentRecord, evaluated["experiment"])
        assert record is not None
        job_id = evidence.enqueue_analysis(session, record)
    status = run_job_now(evaluated["settings"], job_id, log=lambda _m: None)
    with session_scope(factory) as session:
        from mythlab.database.models import JobRecord

        job = session.get(JobRecord, job_id)
        assert status == "completed", job.status_reason if job else None
        latest = evidence.latest_analysis(session, evaluated["experiment"])
        assert latest is not None
        data = evidence.analysis_to_dict(latest)
        check = evidence.reproduce_analysis(session, latest.id)
        resampled = evidence.resample_trials(session, evaluated["settings"], latest.run_id, 6)
    r = data["results"]
    assert r["n_units"] == 24 and r["evidence_level"] == "E1"
    assert data["classification"] == r["classification"]
    assert r["conditions"]["evaluator"]["engine"] == "FakeFish 1.0"
    assert r["conditions"]["evaluator"]["limit_value"] == 50_000
    assert r["conditions"]["trials_stopped_by_time_cap"] == 0
    assert data["method"]["bootstrap"]["replicates"] == an.REPLICATES
    assert data["method"]["experiment"]["spec_sha256"]
    assert check == {
        "analysis_id": latest.id,
        "identical": True,
        "differences": [],
        "classification": data["classification"],
    }
    assert resampled["sampled"] == 6 and resampled["mismatches"] == []


@pytestmark_engine
def test_reproduce_notices_a_changed_result(evaluated: dict[str, Any]) -> None:
    factory = evaluated["factory"]
    with session_scope(factory) as session:
        record = session.get(ExperimentRecord, evaluated["experiment"])
        assert record is not None
        stored = evidence.store_analysis(session, record, replicates=300)
        results = json.loads(stored.results_json)
        results["contrasts"][0]["descriptive"]["mean"] += 0.001
        stored.results_json = json.dumps(results)
        session.flush()
        check = evidence.reproduce_analysis(session, stored.id)
    assert check["identical"] is False
    assert check["differences"] == ["contrasts[0].descriptive.mean"]


@pytestmark_engine
def test_analysis_needs_a_complete_run(tmp_path: Path, fake_engine: Callable[..., Path]) -> None:
    settings = make_settings(tmp_path, stockfish_path=fake_engine())
    init_data_dir(settings, allow_same_device=True)
    upgrade_database(settings)
    factory = make_session_factory(make_engine(settings))
    lab: dict[str, Any] = {"settings": settings, "factory": factory}
    lab["profile"] = reproducible_profile(factory, settings, fake_engine())
    lab["dataset"] = build_fen_dataset(factory, settings, bishop_pair_fens(300))
    experiment = locked(lab, lab["dataset"], n_units=12)
    with session_scope(factory) as session:
        record = session.get(ExperimentRecord, experiment)
        assert record is not None
        with pytest.raises(evidence.AnalysisError, match="no complete primary run"):
            evidence.enqueue_analysis(session, record)


@pytestmark_engine
def test_api_and_cli_analyse_and_report(
    evaluated: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    from fastapi.testclient import TestClient

    from app.main import create_app
    from mythlab.cli import main

    exp = evaluated["experiment"]
    settings = evaluated["settings"]
    with TestClient(create_app(settings)) as api:
        assert api.get(f"/api/experiments/{exp}/analysis").status_code == 404
        assert api.get(f"/api/experiments/{exp}/runs").json()["analysis"] is None
        res = api.post(f"/api/experiments/{exp}/analyses")
        assert res.status_code == 202
        job_id = res.json()["job_id"]
    run_job_now(settings, job_id, log=lambda _m: None)
    with TestClient(create_app(settings)) as api:
        data = api.get(f"/api/experiments/{exp}/analysis").json()
        assert data["results"]["n_units"] == 24
        assert api.get(f"/api/experiments/{exp}/runs").json()["analysis"]["id"] == data["id"]

    assert main(["experiment", "report", exp], settings) == 0
    out = capsys.readouterr().out
    assert data["results"]["label"] in out and "ROPE [-0.020, +0.020]" in out
    assert main(["experiment", "reproduce", exp, "--sample", "4"], settings) == 0
    out = capsys.readouterr().out
    assert "reproduced exactly" in out and "every score and best move matched" in out
    assert main(["experiment", "analyse", exp, "--now"], settings) == 0
    with session_scope(evaluated["factory"]) as session:
        assert session.query(AnalysisRecord).count() == 2
