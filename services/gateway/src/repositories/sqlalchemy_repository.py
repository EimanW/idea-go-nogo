from collections.abc import Sequence
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from schemas import DimensionScore, StudentProfile, Verdict

from ..domain import ProfileSnapshot
from ..models import (
    Approval,
    Conversation,
    DimensionScoreRecord,
    Idea,
    IdeaVersion,
    Profile,
    Run,
    User,
    VerdictRecord,
)


class SQLAlchemyGatewayRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def create_user(
        self, email: str, password_hash: str, user_id: str | None = None
    ) -> User:
        with self._session_factory.begin() as session:
            user = (
                User(email=email, password_hash=password_hash)
                if user_id is None
                else User(id=user_id, email=email, password_hash=password_hash)
            )
            session.add(user)
            session.flush()
        return user

    def get_user(self, user_id: str) -> User | None:
        with self._session_factory() as session:
            return session.get(User, user_id)

    def get_user_by_email(self, email: str) -> User | None:
        with self._session_factory() as session:
            return session.scalar(select(User).where(User.email == email))

    def get_profile(self, user_id: str) -> ProfileSnapshot | None:
        with self._session_factory() as session:
            row = session.get(Profile, user_id)
            if row is None:
                return None
            return ProfileSnapshot(
                profile=StudentProfile.model_validate(
                    {
                        "user_id": row.user_id,
                        "skills": row.skills,
                        "hours_per_week": row.hours_per_week,
                        "weeks_available": row.weeks_available,
                        "team_size": row.team_size,
                        "compute": row.compute,
                        "goal": row.goal,
                        "interests": row.interests,
                    }
                ),
                profile_version=row.profile_version,
            )

    def save_profile(self, profile: StudentProfile) -> ProfileSnapshot:
        with self._session_factory.begin() as session:
            row = session.get(Profile, profile.user_id, with_for_update=True)
            values = {
                "skills": profile.skills,
                "hours_per_week": profile.hours_per_week,
                "weeks_available": profile.weeks_available,
                "team_size": profile.team_size,
                "compute": profile.compute,
                "goal": profile.goal,
                "interests": profile.interests,
            }
            if row is None:
                row = Profile(
                    user_id=profile.user_id,
                    profile_version=1,
                    **values,
                )
                session.add(row)
            else:
                for field, value in values.items():
                    setattr(row, field, value)
                row.profile_version += 1
            session.flush()
            return ProfileSnapshot(
                profile=profile,
                profile_version=row.profile_version,
            )

    def create_idea(
        self, user_id: str, title: str, source: Literal["own", "generated"]
    ) -> Idea:
        with self._session_factory.begin() as session:
            idea = Idea(user_id=user_id, title=title, source=source)
            session.add(idea)
            session.flush()
        return idea

    def create_idea_version(
        self, idea_id: str, version: int, text: str
    ) -> IdeaVersion:
        with self._session_factory.begin() as session:
            idea_version = IdeaVersion(idea_id=idea_id, version=version, text=text)
            session.add(idea_version)
            session.flush()
        return idea_version

    def save_verdict(
        self,
        version_id: str,
        verdict: str,
        score: float | None,
        confidence: float | None,
        payload: dict[str, Any],
        dimension_scores: Sequence[DimensionScore],
    ) -> VerdictRecord:
        with self._session_factory.begin() as session:
            return self._save_verdict(session, version_id, verdict, score, confidence,
                                      payload, dimension_scores)

    @staticmethod
    def _save_verdict(
        session: Session, version_id: str, verdict: str, score: float | None,
        confidence: float | None, payload: dict[str, Any], dimension_scores: Sequence[DimensionScore],
    ) -> VerdictRecord:
        record = VerdictRecord(
            version_id=version_id, verdict=verdict, score=score, confidence=confidence, payload=payload,
        )
        session.add(record)
        session.flush()
        session.add_all([
            DimensionScoreRecord(
                verdict_id=record.id, dimension=dimension.dimension.value, score=dimension.score,
                confidence=dimension.confidence, evidence_ids=dimension.evidence_ids,
            )
            for dimension in dimension_scores
        ])
        session.flush()
        return record

    def finalize_live_run(self, run_id: str, user_id: str, result: dict[str, object]) -> Run:
        with self._session_factory.begin() as session:
            run = session.scalar(select(Run).where(Run.id == run_id, Run.user_id == user_id).with_for_update())
            if run is None:
                raise LookupError("Run not found")
            if run.status in {"completed", "error", "declined"}:
                return run

            if run.kind == "discover":
                items = result.get("ideas")
                if not isinstance(items, list):
                    raise ValueError("Invalid discovery result")
                saved = []
                for row in items:
                    if not isinstance(row, dict) or not isinstance(row.get("title"), str):
                        raise ValueError("Invalid discovery idea")
                    if not isinstance(row.get("text"), str):
                        raise ValueError("Invalid discovery text")
                    verdict = Verdict.model_validate(row.get("verdict"))
                    if verdict.run_id != run_id or verdict.idea_id != row.get("id"):
                        raise ValueError("Invalid discovery verdict owner")
                    idea = Idea(user_id=user_id, title=row["title"], source="generated")
                    session.add(idea)
                    session.flush()
                    version = IdeaVersion(idea_id=idea.id, version=1, text=row["text"])
                    session.add(version)
                    session.flush()
                    verdict = verdict.model_copy(update={
                        "idea_id": idea.id, "version": 1,
                        "versions": {**verdict.versions, "source_idea_id": verdict.idea_id},
                    })
                    payload = verdict.model_dump(mode="json")
                    self._save_verdict(session, version.id, verdict.verdict, verdict.score,
                                       verdict.confidence, payload, verdict.scores)
                    saved.append({**row, "id": idea.id, "verdict": payload})
                result = {**result, "ideas": saved}
            else:
                verdict = Verdict.model_validate(result)
                validated_version = session.scalar(
                    select(IdeaVersion).join(Idea, IdeaVersion.idea_id == Idea.id).where(
                        Idea.user_id == user_id, Idea.id == verdict.idea_id,
                        IdeaVersion.version == verdict.version,
                    )
                )
                if validated_version is None or verdict.run_id != run_id:
                    raise ValueError("Invalid validation verdict owner or version")
                self._save_verdict(session, validated_version.id, verdict.verdict, verdict.score,
                                   verdict.confidence, result, verdict.scores)
            run.status = "completed"
            run.result = result
            session.flush()
            return run

    def create_run(
        self, user_id: str, kind: Literal["discover", "validate"], status: str
    ) -> Run:
        with self._session_factory.begin() as session:
            run = Run(user_id=user_id, kind=kind, status=status)
            session.add(run)
            session.flush()
        return run

    def get_owned_run(self, run_id: str, user_id: str) -> Run | None:
        with self._session_factory() as session:
            return session.scalar(
                select(Run).where(Run.id == run_id, Run.user_id == user_id)
            )

    def set_run_result(
        self, run_id: str, status: str, result: dict[str, object] | None
    ) -> Run:
        with self._session_factory.begin() as session:
            run = session.get(Run, run_id, with_for_update=True)
            if run is None:
                raise LookupError(f"Run {run_id} was not found")
            run.status = status
            run.result = result
            session.flush()
        return run

    def get_owned_idea(self, idea_id: str, user_id: str) -> Idea | None:
        with self._session_factory() as session:
            return session.scalar(
                select(Idea).where(Idea.id == idea_id, Idea.user_id == user_id)
            )

    def list_ideas(self, user_id: str) -> list[Idea]:
        with self._session_factory() as session:
            return list(
                session.scalars(
                    select(Idea).where(Idea.user_id == user_id).order_by(Idea.created_at)
                )
            )

    def create_approval(self, run_id: str, action: str, decision: str) -> Approval:
        with self._session_factory.begin() as session:
            approval = Approval(run_id=run_id, action=action, decision=decision)
            session.add(approval)
            session.flush()
        return approval

    def save_conversation(
        self, idea_id: str, turns: list[dict[str, object]]
    ) -> Conversation:
        with self._session_factory.begin() as session:
            conversation = session.get(Conversation, idea_id)
            if conversation is None:
                conversation = Conversation(idea_id=idea_id, turns=turns)
                session.add(conversation)
            else:
                conversation.turns = turns
            session.flush()
        return conversation

    def get_idea_versions(self, idea_id: str) -> list[IdeaVersion]:
        with self._session_factory() as session:
            return list(
                session.scalars(
                    select(IdeaVersion)
                    .where(IdeaVersion.idea_id == idea_id)
                    .order_by(IdeaVersion.version)
                )
            )

    def get_latest_verdict(self, idea_id: str) -> VerdictRecord | None:
        with self._session_factory() as session:
            return session.scalar(
                select(VerdictRecord)
                .join(IdeaVersion, VerdictRecord.version_id == IdeaVersion.id)
                .where(IdeaVersion.idea_id == idea_id)
                .order_by(IdeaVersion.version.desc())
                .limit(1)
            )
