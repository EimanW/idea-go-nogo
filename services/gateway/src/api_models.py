from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from schemas import Dimension, StudentProfile, Verdict


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, password: str) -> str:
        if len(password.encode("utf-8")) > 72:
            raise ValueError("password cannot exceed 72 UTF-8 bytes")
        return password


class LoginRequest(RegisterRequest):
    pass


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class ProfileResponse(BaseModel):
    profile: StudentProfile
    profile_version: int


class DiscoverRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=2000)


class ValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idea_text: str = Field(min_length=1, max_length=20_000)
    title: str = Field(default="My idea", min_length=1, max_length=500)
    idea_id: str | None = None


class RunResponse(BaseModel):
    run_id: str
    cache_hit: bool = False


class RunStatusResponse(BaseModel):
    run_id: str
    kind: str
    status: str
    cost_usd: float
    result: dict[str, object] | None


class StreamEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal[
        "agent_started",
        "tool_call",
        "llm_call",
        "spend",
        "question",
        "approval_needed",
        "done",
        "error",
    ]
    agent: str
    detail: dict[str, object]
    cost_usd_total: float = Field(ge=0)
    ts: datetime


class AnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: str = Field(min_length=1, max_length=200)
    answer: str = Field(min_length=1, max_length=5000)


class ApproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approve: bool


class ChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1, max_length=200)


class WhatIfRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: Dimension
    new_score: float = Field(ge=0, le=5)

    @field_validator("new_score")
    @classmethod
    def validate_score_step(cls, new_score: float) -> float:
        if new_score * 2 % 1 != 0:
            raise ValueError("new_score must use 0.5-point steps")
        return new_score


class IdeaResponse(BaseModel):
    id: str
    title: str
    source: str
    created_at: datetime


class IdeaVersionResponse(BaseModel):
    version: int
    text: str
    created_at: datetime


class CompareResponse(BaseModel):
    idea_a: dict[str, object]
    idea_b: dict[str, object]
    dimensions: dict[str, dict[str, float | None]]


class WhatIfResponse(BaseModel):
    idea_id: str
    version: int
    verdict: Verdict


class DownstreamRunResponse(BaseModel):
    status: str
    result: dict[str, object] | None = None


class DownstreamAnswer(BaseModel):
    accepted: bool


class DownstreamApproval(BaseModel):
    accepted: bool
