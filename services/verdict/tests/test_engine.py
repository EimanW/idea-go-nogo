from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from services.verdict.src.config import VerdictConfig, load_config
from services.verdict.src.engine import (
    _classify,
    _redistribute_weight,
    apply_challenges,
    calculate_verdict,
)
from services.verdict.src.models import AcceptedObjection, VerdictRequest
from schemas import Dimension, DimensionScore

from .conftest import build_request


def test_worked_example_is_borderline_and_whatif_can_be_stable(
    config: VerdictConfig,
) -> None:
    request = build_request()
    result = calculate_verdict(request, config)
    assert result.score == 70.5
    assert result.verdict == "GO"
    assert result.stability == "BORDERLINE"
    feasibility_flip = next(
        flip
        for flip in result.sensitivity.flips
        if flip.change == "feasibility weight -20%"
    )
    assert feasibility_flip.score == pytest.approx(69.87, abs=0.01)
    assert feasibility_flip.verdict == "PIVOT"

    whatif_request = request.model_copy(
        update={
            "scores": [
                score.model_copy(update={"score": 3.0})
                if score.dimension == Dimension.COMPETITION
                else score
                for score in request.scores
            ],
            "version": 2,
        }
    )
    whatif = calculate_verdict(whatif_request, config)
    assert whatif.score == 73.5
    assert whatif.verdict == "GO"
    assert whatif.stability == "STABLE"


def test_verdict_evidence_defaults_to_empty(config: VerdictConfig) -> None:
    result = calculate_verdict(build_request(), config)
    assert result.evidence == []


def test_decision_threshold_and_floor_edges(config: VerdictConfig) -> None:
    scores = [
        DimensionScore(
            dimension=dimension,
            score=3.5,
            confidence=0.9,
            evidence_ids=["card_0001#c1"],
            rubric_version="r1",
            model="scorer-v1",
        )
        for dimension in Dimension
    ]
    assert _classify(70, scores, config) == ("GO", None)
    assert _classify(69.9, scores, config) == ("PIVOT", Dimension.DEMAND_PAIN)
    assert _classify(50, scores, config) == ("PIVOT", Dimension.DEMAND_PAIN)
    assert _classify(49.9, scores, config) == ("NO-GO", Dimension.DEMAND_PAIN)

    floor = config.thresholds.floor
    at_floor = [
        score.model_copy(update={"score": floor})
        if score.dimension == Dimension.DEMAND_PAIN
        else score.model_copy(update={"score": 5.0})
        for score in scores
    ]
    below_floor = [
        score.model_copy(update={"score": floor - 0.1})
        if score.dimension == Dimension.DEMAND_PAIN
        else score.model_copy(update={"score": 5.0})
        for score in scores
    ]
    assert _classify(70, at_floor, config) == ("GO", None)
    assert _classify(70, below_floor, config) == ("PIVOT", Dimension.DEMAND_PAIN)

    learning_zero = [
        score.model_copy(update={"score": 0.0})
        if score.dimension == Dimension.LEARNING
        else score.model_copy(update={"score": 3.5})
        for score in scores
    ]
    assert _classify(70, learning_zero, config) == ("GO", None)


@pytest.mark.parametrize(
    ("score", "expected"),
    [(3.5, 2.5), (3.0, 2.0), (0.5, 0.0)],
)
def test_challenge_score_caps_and_never_goes_below_zero(
    config: VerdictConfig, score: float, expected: float
) -> None:
    original = DimensionScore(
        dimension=Dimension.DEMAND_PAIN,
        score=score,
        confidence=0.9,
        evidence_ids=["card_0001#c1"],
        rubric_version="r1",
        model="scorer-v1",
    )
    objections = [
        AcceptedObjection(dimension=Dimension.DEMAND_PAIN, evidence_ids=["x"])
        for _ in range(3)
    ]
    revised = apply_challenges([original], objections)[0]
    assert revised.score == expected
    assert revised.confidence == pytest.approx(0.6)
    assert original.score == score


def test_challenge_single_and_double_objections() -> None:
    original = DimensionScore(
        dimension=Dimension.RISK,
        score=4.0,
        confidence=0.8,
        evidence_ids=[],
        rubric_version="r1",
        model="scorer-v1",
    )
    for count, expected_score, expected_confidence in (
        (1, 3.5, 0.7),
        (2, 3.0, 0.6),
    ):
        objections = [
            AcceptedObjection(dimension=Dimension.RISK, evidence_ids=[])
            for _ in range(count)
        ]
        result = apply_challenges([original], objections)[0]
        assert result.score == expected_score
        assert result.confidence == pytest.approx(expected_confidence)


def test_evidence_feasibility_risk_and_duplicate_gates(
    config: VerdictConfig,
) -> None:
    low_evidence = calculate_verdict(
        build_request(n_sources=2, n_platforms=1), config
    )
    assert low_evidence.verdict == "INSUFFICIENT_EVIDENCE"
    assert "1 more source" in low_evidence.gate_reasons["evidence"]
    assert "1 more platform" in low_evidence.gate_reasons["evidence"]
    assert low_evidence.gates.evidence == "fail"

    too_much_effort = calculate_verdict(
        build_request(effort_hours=400), config
    )
    assert too_much_effort.verdict == "NO-GO"
    assert too_much_effort.gate_reasons["feasibility"] == "Needs 400h, you have 240h"
    assert too_much_effort.gates.feasibility == "fail"

    blocked = calculate_verdict(
        build_request(risk_blockers=["unavailable dataset"]), config
    )
    assert blocked.verdict == "NO-GO"
    assert "unavailable dataset" in blocked.gate_reasons["risk"]
    assert blocked.gates.risk == "fail"

    duplicate_request = build_request(duplicate_product="Existing App")
    duplicate_request = duplicate_request.model_copy(
        update={
            "scores": [
                score.model_copy(update={"score": 2.5})
                if score.dimension == Dimension.DIFFERENTIATION
                else score
                for score in duplicate_request.scores
            ]
        }
    )
    duplicate = calculate_verdict(duplicate_request, config)
    assert duplicate.verdict == "NO-GO"
    assert "Existing App" in duplicate.gate_reasons["duplicate"]
    assert duplicate.gates.duplicate == "fail"

    differentiated = calculate_verdict(
        build_request(duplicate_product="Existing App"), config
    )
    assert differentiated.gates.duplicate == "pass"


def test_abstention_and_confidence_threshold(config: VerdictConfig) -> None:
    missing_score = calculate_verdict(
        build_request(scores={
            Dimension.DEMAND_PAIN: 3.5,
            Dimension.COMPETITION: None,
            Dimension.DIFFERENTIATION: 3.0,
            Dimension.FEASIBILITY: 4.0,
            Dimension.RISK: 3.5,
            Dimension.LEARNING: 4.5,
        }),
        config,
    )
    assert missing_score.verdict == "INSUFFICIENT_EVIDENCE"
    assert "competition" in missing_score.gate_reasons["scores"]

    exact_confidence = (0.5 - 0.3 * 3 / 5) / 0.7
    meets_threshold = calculate_verdict(
        build_request(confidence=exact_confidence, n_sources=3), config
    )
    too_low = calculate_verdict(
        build_request(confidence=exact_confidence - 0.01, n_sources=3), config
    )
    assert meets_threshold.verdict != "INSUFFICIENT_EVIDENCE"
    assert meets_threshold.confidence == pytest.approx(0.5)
    assert too_low.verdict == "INSUFFICIENT_EVIDENCE"
    assert too_low.gate_reasons["confidence"] == "Confidence too low"


def test_weight_redistribution_preserves_total(config: VerdictConfig) -> None:
    weights = config.weights["portfolio"]
    adjusted = _redistribute_weight(weights, Dimension.FEASIBILITY, 0.8)
    assert sum(adjusted.values()) == pytest.approx(100)
    assert adjusted[Dimension.FEASIBILITY] == 20


def test_what_would_make_go_returns_stable_single_dimension_changes(
    config: VerdictConfig,
) -> None:
    stricter_config = config.model_copy(
        update={
            "thresholds": config.thresholds.model_copy(
                update={"T_go": 72}
            )
        }
    )
    result = calculate_verdict(build_request(), stricter_config)
    assert result.verdict == "PIVOT"
    assert result.what_would_make_go
    assert len(result.what_would_make_go) <= 3
    assert all(option.new_verdict == "GO" for option in result.what_would_make_go)
    assert all(option.new_score >= 72 for option in result.what_would_make_go)


def test_scores_without_evidence_abstain(config: VerdictConfig) -> None:
    request = build_request()
    request.scores[0].evidence_ids.clear()
    result = calculate_verdict(request, config)
    assert result.verdict == "INSUFFICIENT_EVIDENCE"
    assert "evidence" in result.gate_reasons["scores"]


def test_determinism_for_repeated_inputs(config: VerdictConfig) -> None:
    request = build_request()
    outputs = [calculate_verdict(request, config).model_dump(mode="json") for _ in range(100)]
    assert all(output == outputs[0] for output in outputs)


def test_config_rejects_weights_not_summing_to_100(tmp_path: Path) -> None:
    config = load_config()
    raw = config.model_dump(mode="json")
    raw["weights"]["startup"]["demand_pain"] = 24
    path = tmp_path / "invalid.yaml"

    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ValidationError, match="weights must sum to 100"):
        load_config(path)


def test_config_rejects_threshold_order_and_incomplete_dimensions(
    config: VerdictConfig,
) -> None:
    raw = config.model_dump(mode="json")
    raw["thresholds"]["T_no"] = raw["thresholds"]["T_go"]
    with pytest.raises(ValidationError, match="T_no must be less than T_go"):
        type(config).model_validate(raw)

    raw = config.model_dump(mode="json")
    del raw["weights"]["startup"]["learning"]
    with pytest.raises(ValidationError, match="every dimension exactly once"):
        type(config).model_validate(raw)


def test_request_rejects_duplicate_dimensions_and_invalid_score_steps() -> None:
    request = build_request()
    duplicate_dimension = request.model_dump(mode="python")
    duplicate_dimension["scores"][0]["dimension"] = duplicate_dimension["scores"][1][
        "dimension"
    ]
    with pytest.raises(ValidationError, match="each dimension exactly once"):
        VerdictRequest.model_validate(duplicate_dimension)

    invalid_step = request.model_dump(mode="python")
    invalid_step["scores"][0]["score"] = 3.25
    with pytest.raises(ValidationError, match="0.5-point steps"):
        VerdictRequest.model_validate(invalid_step)
