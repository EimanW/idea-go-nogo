from typing import Literal

import pytest

from services.verdict.src.config import VerdictConfig, load_config
from services.verdict.src.models import (
    AcceptedObjection,
    EvidenceSummary,
    VerdictRequest,
)
from schemas import Dimension, DimensionScore, StudentProfile


@pytest.fixture
def config() -> VerdictConfig:
    return load_config()


def build_request(
    *,
    scores: dict[Dimension, float | None] | None = None,
    confidence: float = 0.9,
    goal: Literal["startup", "portfolio", "course_project"] = "portfolio",
    n_sources: int = 5,
    n_platforms: int = 3,
    effort_hours: float = 100,
    risk_blockers: list[str] | None = None,
    duplicate_product: str | None = None,
    objections: list[AcceptedObjection] | None = None,
) -> VerdictRequest:
    selected_scores = scores or {
        Dimension.DEMAND_PAIN: 3.5,
        Dimension.COMPETITION: 2.0,
        Dimension.DIFFERENTIATION: 3.0,
        Dimension.FEASIBILITY: 4.0,
        Dimension.RISK: 3.5,
        Dimension.LEARNING: 4.5,
    }
    return VerdictRequest(
        idea_id="idea-1",
        version=1,
        run_id="run-1",
        profile=StudentProfile(
            user_id="user-1",
            skills=["python"],
            hours_per_week=10,
            weeks_available=12,
            team_size=2,
            compute="laptop",
            goal=goal,
            interests=["education"],
        ),
        scores=[
            DimensionScore(
                dimension=dimension,
                score=score,
                confidence=confidence,
                evidence_ids=[f"card_0001#c{index}"],
                rubric_version="r1",
                model="scorer-v1",
            )
            for index, (dimension, score) in enumerate(selected_scores.items(), start=1)
        ],
        evidence_summary=EvidenceSummary(
            n_sources=n_sources, n_platforms=n_platforms
        ),
        effort_hours_estimate=effort_hours,
        risk_blockers=risk_blockers or [],
        duplicate_product=duplicate_product,
        accepted_objections=objections or [],
    )
