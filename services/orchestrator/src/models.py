from pydantic import BaseModel, Field

from schemas import Dimension, StudentProfile


class RunRequest(BaseModel):
    run_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,128}$")
    user_id: str
    profile: StudentProfile | None = None
    profile_version: int = Field(default=1, ge=1)


class InputCheck(BaseModel):
    run_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,128}$")
    title: str
    idea_text: str


class ValidateStart(RunRequest):
    idea_id: str = Field(min_length=1, max_length=128)
    version: int = Field(default=1, ge=1)
    title: str = "My idea"
    idea_text: str


class DiscoverStart(RunRequest):
    query: str


class Answer(BaseModel):
    question_id: str
    answer: str


class Approval(BaseModel):
    approve: bool


class Challenge(BaseModel):
    claim_id: str = Field(min_length=1, max_length=200)
    version: int | None = Field(default=None, ge=2)


class WhatIf(BaseModel):
    version: int = Field(ge=2)
    dimension: Dimension
    new_score: float = Field(ge=0, le=5)
