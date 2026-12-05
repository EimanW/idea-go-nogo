from collections.abc import Sequence
from typing import Any, Literal

from schemas import DimensionScore

from ..models import Approval, Conversation, Idea, IdeaVersion, Run, VerdictRecord
from ..repositories.interfaces import SessionRepository


class SessionService:
    def __init__(self, repository: SessionRepository) -> None:
        self._repository = repository

    def create_idea(
        self, user_id: str, title: str, source: Literal["own", "generated"]
    ) -> Idea:
        return self._repository.create_idea(user_id, title, source)

    def create_idea_version(
        self, idea_id: str, version: int, text: str
    ) -> IdeaVersion:
        return self._repository.create_idea_version(idea_id, version, text)

    def save_verdict(
        self,
        version_id: str,
        verdict: str,
        score: float | None,
        confidence: float | None,
        payload: dict[str, Any],
        dimension_scores: Sequence[DimensionScore],
    ) -> VerdictRecord:
        return self._repository.save_verdict(
            version_id, verdict, score, confidence, payload, dimension_scores
        )

    def create_run(
        self, user_id: str, kind: Literal["discover", "validate"], status: str
    ) -> Run:
        return self._repository.create_run(user_id, kind, status)

    def create_approval(self, run_id: str, action: str, decision: str) -> Approval:
        return self._repository.create_approval(run_id, action, decision)

    def save_conversation(
        self, idea_id: str, turns: list[dict[str, object]]
    ) -> Conversation:
        return self._repository.save_conversation(idea_id, turns)
