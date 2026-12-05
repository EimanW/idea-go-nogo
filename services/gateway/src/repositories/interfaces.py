from collections.abc import Sequence
from typing import Any, Literal, Protocol

from schemas import DimensionScore, StudentProfile

from ..domain import ProfileSnapshot
from ..models import (
    Approval,
    Conversation,
    Idea,
    IdeaVersion,
    Run,
    User,
    VerdictRecord,
)


class UserRepository(Protocol):
    def create_user(
        self, email: str, password_hash: str, user_id: str | None = None
    ) -> User: ...

    def get_user(self, user_id: str) -> User | None: ...

    def get_user_by_email(self, email: str) -> User | None: ...


class ProfileRepository(Protocol):
    def get_profile(self, user_id: str) -> ProfileSnapshot | None: ...

    def save_profile(self, profile: StudentProfile) -> ProfileSnapshot: ...


class SessionRepository(Protocol):
    def create_idea(
        self, user_id: str, title: str, source: Literal["own", "generated"]
    ) -> Idea: ...

    def create_idea_version(
        self, idea_id: str, version: int, text: str
    ) -> IdeaVersion: ...

    def save_verdict(
        self,
        version_id: str,
        verdict: str,
        score: float | None,
        confidence: float | None,
        payload: dict[str, Any],
        dimension_scores: Sequence[DimensionScore],
    ) -> VerdictRecord: ...

    def create_run(
        self, user_id: str, kind: Literal["discover", "validate"], status: str
    ) -> Run: ...

    def create_approval(self, run_id: str, action: str, decision: str) -> Approval: ...

    def save_conversation(
        self, idea_id: str, turns: list[dict[str, object]]
    ) -> Conversation: ...

    def get_owned_run(self, run_id: str, user_id: str) -> Run | None: ...

    def set_run_result(
        self, run_id: str, status: str, result: dict[str, object] | None
    ) -> Run: ...

    def get_owned_idea(self, idea_id: str, user_id: str) -> Idea | None: ...

    def list_ideas(self, user_id: str) -> list[Idea]: ...

    def get_idea_versions(self, idea_id: str) -> list[IdeaVersion]: ...

    def get_latest_verdict(self, idea_id: str) -> VerdictRecord | None: ...


class CacheRepository(Protocol):
    def get_json(self, key: str) -> dict[str, object] | None: ...

    def set_json(
        self, key: str, value: dict[str, object], ttl_seconds: int
    ) -> None: ...


class DatabaseHealthCheck(Protocol):
    def check_connection(self) -> None: ...


class CacheHealthCheck(Protocol):
    def ping(self) -> bool: ...
