from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from schemas import Dimension, DimensionScore, StudentProfile

DIMENSION_ORDER: tuple[Dimension, ...] = (
    Dimension.DEMAND_PAIN,
    Dimension.COMPETITION,
    Dimension.DIFFERENTIATION,
    Dimension.FEASIBILITY,
    Dimension.RISK,
    Dimension.LEARNING,
)


class EvidenceSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    n_sources: int = Field(ge=0)
    n_platforms: int = Field(ge=0)


class AcceptedObjection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: Dimension
    evidence_ids: list[str]


class VerdictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idea_id: str
    version: int = Field(ge=1)
    run_id: str
    profile: StudentProfile
    scores: list[DimensionScore] = Field(min_length=6, max_length=6)
    evidence_summary: EvidenceSummary
    effort_hours_estimate: float = Field(ge=0)
    risk_blockers: list[str] = Field(default_factory=list)
    duplicate_product: str | None = None
    accepted_objections: list[AcceptedObjection] = Field(default_factory=list)

    @field_validator("scores")
    @classmethod
    def validate_score_steps(cls, scores: list[DimensionScore]) -> list[DimensionScore]:
        for score in scores:
            if score.score is not None and score.score * 2 % 1 != 0:
                raise ValueError("dimension scores must use 0.5-point steps")
        return scores

    @model_validator(mode="after")
    def validate_score_dimensions(self) -> "VerdictRequest":
        dimensions = [score.dimension for score in self.scores]
        if len(set(dimensions)) != len(DIMENSION_ORDER) or set(dimensions) != set(
            DIMENSION_ORDER
        ):
            raise ValueError("scores must contain each dimension exactly once")
        return self


class WhatIfRequest(VerdictRequest):
    dimension: Dimension
    new_score: float = Field(ge=0, le=5)

    @field_validator("new_score")
    @classmethod
    def validate_score_step(cls, new_score: float) -> float:
        if new_score * 2 % 1 != 0:
            raise ValueError("new_score must use 0.5-point steps")
        return new_score
