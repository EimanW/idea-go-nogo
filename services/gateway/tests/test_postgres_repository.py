from collections.abc import Iterator

import pytest
from docker.errors import DockerException  # type: ignore[import-untyped]
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from testcontainers.core.exceptions import ContainerStartException  # type: ignore[import-untyped]
from testcontainers.postgres import PostgresContainer  # type: ignore[import-untyped]

from schemas import Dimension, DimensionScore
from services.gateway.src.models import (
    Base,
    DimensionScoreRecord,
    VerdictRecord,
)
from services.gateway.src.repositories.sqlalchemy_repository import (
    SQLAlchemyGatewayRepository,
)
from .test_services import make_profile


@pytest.fixture(scope="module")
def postgres_engine() -> Iterator[Engine]:
    try:
        container = PostgresContainer(
            "postgres:16",
            username="gateway_test",
            password="gateway_test",
            dbname="gateway_test",
            driver="psycopg",
        )
        container.start()
    except (DockerException, ContainerStartException, OSError) as exc:
        pytest.skip(f"PostgreSQL integration tests require Docker: {exc}")

    engine: Engine | None = None
    try:
        connection_url = container.get_connection_url().replace(
            "postgresql+psycopg2://", "postgresql+psycopg://"
        )
        engine = create_engine(connection_url)
        Base.metadata.create_all(engine)
        yield engine
    finally:
        if engine is not None:
            Base.metadata.drop_all(engine)
            engine.dispose()
        container.stop()


@pytest.fixture
def repository(postgres_engine: Engine) -> SQLAlchemyGatewayRepository:
    sessions: sessionmaker[Session] = sessionmaker(
        bind=postgres_engine, expire_on_commit=False
    )
    return SQLAlchemyGatewayRepository(sessions)


def test_postgres_profile_roundtrip_increments_version(
    repository: SQLAlchemyGatewayRepository,
) -> None:
    user = repository.create_user(
        "profile@example.test", "hashed-password", user_id="profile-user"
    )
    first = repository.save_profile(make_profile(user_id=user.id))
    changed = make_profile(user_id=user.id, hours_per_week=14)
    second = repository.save_profile(changed)
    third = repository.save_profile(changed)
    loaded = repository.get_profile(user.id)

    assert first.profile_version == 1
    assert second.profile_version == 2
    assert third.profile_version == 3
    assert loaded is not None
    assert loaded.profile.hours_per_week == 14
    assert loaded.profile_version == 3


def test_postgres_session_records_and_dimension_scores_persist(
    repository: SQLAlchemyGatewayRepository,
    postgres_engine: Engine,
) -> None:
    user = repository.create_user("session@example.test", "hashed-password")
    idea = repository.create_idea(user.id, "Study planner", "own")
    version = repository.create_idea_version(idea.id, 1, "A planner for students")
    dimension = DimensionScore(
        dimension=Dimension.DEMAND_PAIN,
        score=3.5,
        confidence=0.8,
        evidence_ids=["card_0001#c1"],
        rubric_version="r1",
        model="scorer-v1",
    )
    verdict = repository.save_verdict(
        version.id,
        "GO",
        72,
        0.8,
        {"version": 1},
        [dimension],
    )
    run = repository.create_run(user.id, "discover", "completed")
    approval = repository.create_approval(run.id, "expensive_search", "approved")
    conversation = repository.save_conversation(
        idea.id, [{"role": "user", "content": "Can I build this?"}]
    )
    versions = repository.get_idea_versions(idea.id)

    with Session(postgres_engine) as session:
        persisted_verdict = session.scalar(
            select(VerdictRecord).where(VerdictRecord.id == verdict.id)
        )
        persisted_dimension = session.scalar(
            select(DimensionScoreRecord).where(
                DimensionScoreRecord.verdict_id == verdict.id
            )
        )

    assert versions[0].text == "A planner for students"
    assert persisted_verdict is not None
    assert persisted_verdict.payload == {"version": 1}
    assert persisted_dimension is not None
    assert persisted_dimension.evidence_ids == ["card_0001#c1"]
    assert approval.decision == "approved"
    assert conversation.turns[0]["role"] == "user"

    gate_version = repository.create_idea_version(
        idea.id, 2, "Evidence is insufficient to score the idea."
    )
    gate_verdict = repository.save_verdict(
        gate_version.id,
        "INSUFFICIENT_EVIDENCE",
        None,
        None,
        {"version": 2, "scores": []},
        [],
    )
    assert gate_verdict.score is None
    assert gate_verdict.confidence is None
