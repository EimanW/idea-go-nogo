from collections.abc import Mapping
from typing import Literal

from schemas import (
    Dimension,
    DimensionScore,
    Sensitivity,
    StudentProfile,
    Verdict,
    VerdictFlip,
    VerdictGate,
    WhatWouldMakeGo,
)

from .config import VerdictConfig
from .models import AcceptedObjection, VerdictRequest

DIMENSIONS: tuple[Dimension, ...] = (
    Dimension.DEMAND_PAIN,
    Dimension.COMPETITION,
    Dimension.DIFFERENTIATION,
    Dimension.FEASIBILITY,
    Dimension.RISK,
    Dimension.LEARNING,
)
FLOOR_DIMENSIONS: tuple[Dimension, ...] = DIMENSIONS[:5]
ScoredVerdict = Literal["GO", "PIVOT", "NO-GO"]
VerdictLabel = Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]


def apply_challenges(
    scores: list[DimensionScore],
    objections: list[AcceptedObjection],
) -> list[DimensionScore]:
    objection_counts: dict[Dimension, int] = {}
    for objection in objections:
        objection_counts[objection.dimension] = objection_counts.get(objection.dimension, 0) + 1

    adjusted: list[DimensionScore] = []
    for score in scores:
        count = objection_counts.get(score.dimension, 0)
        if count == 0:
            adjusted.append(score.model_copy(deep=True))
            continue
        revised_score = score.score
        if revised_score is not None:
            revised_score = max(0, revised_score - min(count, 2) * 0.5)
        adjusted.append(
            score.model_copy(
                update={
                    "score": revised_score,
                    "confidence": max(0, score.confidence - count * 0.1),
                }
            )
        )
    return adjusted


def calculate_available_hours(profile: StudentProfile) -> float:
    return profile.hours_per_week * profile.weeks_available * profile.team_size


def _weighted_score(
    scores: list[DimensionScore], weights: Mapping[Dimension, float]
) -> float:
    return sum(
        weights[score.dimension] * score.score
        for score in scores
        if score.score is not None
    ) / 5


def _classify(
    score: float,
    scores: list[DimensionScore],
    config: VerdictConfig,
) -> tuple[ScoredVerdict, Dimension | None]:
    dimension_scores = {item.dimension: item.score for item in scores}

    def floor_order(dimension: Dimension) -> float:
        value = dimension_scores[dimension]
        return value if value is not None else float("inf")

    weakest = min(
        DIMENSIONS,
        key=floor_order,
    )
    floor_breach = False
    for dimension in FLOOR_DIMENSIONS:
        value = dimension_scores[dimension]
        if value is not None and value < config.thresholds.floor:
            floor_breach = True
            break
    if score >= config.thresholds.T_go and not floor_breach:
        return "GO", None
    if score >= config.thresholds.T_no or floor_breach:
        return "PIVOT", weakest
    return "NO-GO", weakest


def _redistribute_weight(
    weights: Mapping[Dimension, float], dimension: Dimension, multiplier: float
) -> dict[Dimension, float]:
    revised = dict(weights)
    old_weight = revised[dimension]
    new_weight = old_weight * multiplier
    delta = new_weight - old_weight
    other_total = sum(weight for key, weight in revised.items() if key != dimension)
    revised[dimension] = new_weight
    for key, weight in weights.items():
        if key != dimension:
            revised[key] = weight - delta * weight / other_total
    return revised


def _score_sensitivity(
    scores: list[DimensionScore],
    weights: Mapping[Dimension, float],
    config: VerdictConfig,
) -> tuple[str, list[VerdictFlip]]:
    base_score = _weighted_score(scores, weights)
    base_verdict, _ = _classify(base_score, scores, config)
    flips: list[VerdictFlip] = []

    for dimension in DIMENSIONS:
        for multiplier in (1.2, 0.8):
            changed_weights = _redistribute_weight(weights, dimension, multiplier)
            changed_score = _weighted_score(scores, changed_weights)
            changed_verdict, _ = _classify(changed_score, scores, config)
            if changed_verdict != base_verdict:
                change_pct = round((multiplier - 1) * 100)
                flips.append(
                    VerdictFlip(
                        change=f"{dimension.value} weight {change_pct:+d}%",
                        score=round(changed_score, 2),
                        verdict=changed_verdict,
                    )
                )

    least_confident = min(scores, key=lambda item: (item.confidence, DIMENSIONS.index(item.dimension)))
    assert least_confident.score is not None
    for delta in (1, -1):
        revised_score = min(5, max(0, least_confident.score + delta))
        revised_scores = [
            item.model_copy(update={"score": revised_score})
            if item.dimension == least_confident.dimension
            else item
            for item in scores
        ]
        changed_score = _weighted_score(revised_scores, weights)
        changed_verdict, _ = _classify(changed_score, revised_scores, config)
        if changed_verdict != base_verdict:
            flips.append(
                VerdictFlip(
                    change=f"{least_confident.dimension.value} score {delta:+d}",
                    score=round(changed_score, 2),
                    verdict=changed_verdict,
                )
            )
    return base_verdict, flips


def _score_confidence(scores: list[DimensionScore], n_sources: int) -> float:
    return 0.7 * sum(item.confidence for item in scores) / len(scores) + 0.3 * min(
        1, n_sources / 5
    )


def _make_what_would_make_go(
    request: VerdictRequest,
    scores: list[DimensionScore],
    weights: Mapping[Dimension, float],
    config: VerdictConfig,
) -> list[WhatWouldMakeGo]:
    candidates: list[tuple[float, int, Dimension, float, float]] = []
    for dimension_index, dimension in enumerate(DIMENSIONS):
        item = next(score for score in scores if score.dimension == dimension)
        assert item.score is not None
        for step in range(1, int((5 - item.score) / 0.5) + 1):
            target = item.score + step * 0.5
            revised_scores = [
                score.model_copy(update={"score": target})
                if score.dimension == dimension
                else score
                for score in scores
            ]
            score_value = _weighted_score(revised_scores, weights)
            verdict, _ = _classify(score_value, revised_scores, config)
            if verdict != "GO":
                continue
            stable_verdict, flips = _score_sensitivity(
                revised_scores, weights, config
            )
            if stable_verdict == "GO" and not flips:
                candidates.append(
                    (target - item.score, dimension_index, dimension, item.score, target)
                )
                break

    candidates.sort(key=lambda candidate: (candidate[0], candidate[1]))
    return [
        WhatWouldMakeGo(
            change=f"Raise {dimension.value} from {from_score:g} to {to_score:g}",
            dimension=dimension,
            from_score=from_score,
            to_score=to_score,
            new_score=round(
                _weighted_score(
                    [
                        item.model_copy(update={"score": to_score})
                        if item.dimension == dimension
                        else item
                        for item in scores
                    ],
                    weights,
                ),
                2,
            ),
            new_verdict="GO",
        )
        for _, _, dimension, from_score, to_score in candidates[:3]
    ]


def _failed_verdict(
    request: VerdictRequest,
    config: VerdictConfig,
    scores: list[DimensionScore],
    verdict: VerdictLabel,
    gate_reasons: dict[str, str],
    gates: dict[str, str],
    weights: dict[Dimension, float],
    weakest: Dimension | None = None,
) -> Verdict:
    return Verdict(
        idea_id=request.idea_id,
        version=request.version,
        run_id=request.run_id,
        verdict=verdict,
        stability="STABLE",
        score=None,
        confidence=None,
        gates=VerdictGate.model_validate(gates),
        gate_reasons=gate_reasons,
        weights=weights,
        thresholds=config.thresholds.model_dump(),
        scores=scores,
        weakest_dimension=weakest,
        what_would_make_go=[],
        sensitivity=Sensitivity(runs=0, flipped=False, flips=[]),
        versions={
            "engine": config.engine_version,
            "rubrics": ",".join(sorted({score.rubric_version for score in scores})),
            "profile_weights": config.weights_version,
        },
    )


def calculate_verdict(
    request: VerdictRequest,
    config: VerdictConfig,
    *,
    include_what_would_make_go: bool = True,
) -> Verdict:
    scores = apply_challenges(request.scores, request.accepted_objections)
    weights = dict(config.weights[request.profile.goal])
    gates = {
        "evidence": "pass",
        "feasibility": "pass",
        "risk": "pass",
        "duplicate": "pass",
    }
    gate_reasons: dict[str, str] = {}

    missing: list[str] = []
    if request.evidence_summary.n_sources < 3:
        missing.append(f"{3 - request.evidence_summary.n_sources} more source(s)")
    if request.evidence_summary.n_platforms < 2:
        missing.append(f"{2 - request.evidence_summary.n_platforms} more platform(s)")
    if missing:
        gates["evidence"] = "fail"
        gate_reasons["evidence"] = "Missing " + " and ".join(missing)
        return _failed_verdict(
            request, config, scores, "INSUFFICIENT_EVIDENCE", gate_reasons, gates, weights
        )

    available_hours = calculate_available_hours(request.profile)
    if request.effort_hours_estimate > available_hours:
        gates["feasibility"] = "fail"
        gate_reasons["feasibility"] = (
            f"Needs {request.effort_hours_estimate:g}h, you have {available_hours:g}h"
        )
        return _failed_verdict(
            request, config, scores, "NO-GO", gate_reasons, gates, weights
        )

    if request.risk_blockers:
        gates["risk"] = "fail"
        gate_reasons["risk"] = f"Risk blocker: {request.risk_blockers[0]}"
        return _failed_verdict(
            request, config, scores, "NO-GO", gate_reasons, gates, weights
        )

    differentiation = next(
        score.score for score in scores if score.dimension == Dimension.DIFFERENTIATION
    )
    if request.duplicate_product is not None and (
        differentiation is None or differentiation < 3
    ):
        gates["duplicate"] = "fail"
        gate_reasons["duplicate"] = (
            f"Insufficient differentiation from {request.duplicate_product}"
        )
        return _failed_verdict(
            request, config, scores, "NO-GO", gate_reasons, gates, weights
        )

    abstained = next(
        (score for score in scores if score.score is None or not score.evidence_ids),
        None,
    )
    if abstained is not None:
        reason = (
            f"Missing score for {abstained.dimension.value}"
            if abstained.score is None
            else f"Missing evidence for {abstained.dimension.value}"
        )
        return _failed_verdict(
            request,
            config,
            scores,
            "INSUFFICIENT_EVIDENCE",
            {**gate_reasons, "scores": reason},
            gates,
            weights,
        )

    weighted_score = _weighted_score(scores, weights)
    confidence = _score_confidence(scores, request.evidence_summary.n_sources)
    if confidence < config.thresholds.min_confidence:
        insufficient = _failed_verdict(
            request,
            config,
            scores,
            "INSUFFICIENT_EVIDENCE",
            {**gate_reasons, "confidence": "Confidence too low"},
            gates,
            weights,
        )
        return insufficient.model_copy(
            update={"score": round(weighted_score, 2), "confidence": round(confidence, 4)}
        )

    verdict, weakest = _classify(weighted_score, scores, config)
    base_verdict, flips = _score_sensitivity(scores, weights, config)
    assert base_verdict == verdict
    what_would_make_go: list[WhatWouldMakeGo] = []
    if include_what_would_make_go and verdict != "GO":
        what_would_make_go = _make_what_would_make_go(
            request, scores, weights, config
        )
    return Verdict(
        idea_id=request.idea_id,
        version=request.version,
        run_id=request.run_id,
        verdict=verdict,
        stability="BORDERLINE" if flips else "STABLE",
        score=round(weighted_score, 2),
        confidence=round(confidence, 4),
        gates=VerdictGate.model_validate(gates),
        gate_reasons=gate_reasons,
        weights=weights,
        thresholds=config.thresholds.model_dump(),
        scores=scores,
        weakest_dimension=weakest,
        what_would_make_go=what_would_make_go,
        sensitivity=Sensitivity(runs=14, flipped=bool(flips), flips=flips),
        versions={
            "engine": config.engine_version,
            "rubrics": ",".join(sorted({score.rubric_version for score in scores})),
            "profile_weights": config.weights_version,
        },
    )
