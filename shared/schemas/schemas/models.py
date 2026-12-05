from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Dimension(StrEnum):
    DEMAND_PAIN = "demand_pain"
    COMPETITION = "competition"
    DIFFERENTIATION = "differentiation"
    FEASIBILITY = "feasibility"
    RISK = "risk"
    LEARNING = "learning"


class StudentProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    skills: list[str]
    hours_per_week: float = Field(ge=0)
    weeks_available: int = Field(ge=0)
    team_size: int = Field(ge=1)
    compute: Literal["laptop", "free_gpu", "paid"]
    goal: Literal["startup", "portfolio", "course_project"]
    interests: list[str]


class DimensionScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: Dimension
    score: float | None = Field(ge=0, le=5)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str]
    features: dict[str, float] = Field(default_factory=dict)
    reason: str = ""
    rubric_version: str
    model: str


class IdeaCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    summary: str
    problem: str
    customer: str
    niche_tags: list[str]
    stage: str
    funding_usd: float | None
    source: str
    url: str
    published_at: datetime | None
    fetched_at: datetime
    text: str


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    card_id: str
    quote: str
    source: str
    url: str
    retrieved_at: datetime


class VerdictGate(BaseModel):
    evidence: Literal["pass", "fail"]
    feasibility: Literal["pass", "fail"]
    risk: Literal["pass", "fail"]
    duplicate: Literal["pass", "fail"]


class VerdictFlip(BaseModel):
    change: str
    score: float
    verdict: Literal["GO", "PIVOT", "NO-GO"]


class Sensitivity(BaseModel):
    runs: int
    flipped: bool
    flips: list[VerdictFlip]


class WhatWouldMakeGo(BaseModel):
    change: str
    dimension: Dimension
    from_score: float
    to_score: float
    new_score: float
    new_verdict: Literal["GO"]


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idea_id: str
    version: int
    run_id: str
    verdict: Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
    stability: Literal["STABLE", "BORDERLINE"]
    score: float | None = Field(ge=0, le=100)
    confidence: float | None = Field(ge=0, le=1)
    gates: VerdictGate
    gate_reasons: dict[str, str]
    weights: dict[Dimension, float]
    thresholds: dict[str, float]
    scores: list[DimensionScore]
    evidence: list[EvidenceItem] = Field(default_factory=list)
    weakest_dimension: Dimension | None
    what_would_make_go: list[WhatWouldMakeGo]
    sensitivity: Sensitivity
    versions: dict[str, str]


class TraceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    step_id: str
    parent_step: str | None
    agent: str
    kind: Literal["tool_call", "llm_call", "decision"]
    tool: str | None
    input: dict[str, object]
    output: dict[str, object]
    tokens_in: int | None
    tokens_out: int | None
    cost_usd: float | None
    latency_ms: float | None
    retries: int
    model: str | None
    cache_hit: bool
    error: str | None
    ts: datetime
