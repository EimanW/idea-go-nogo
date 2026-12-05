import json
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from schemas import DimensionScore, StudentProfile
from services.gateway.src.domain import ProfileSnapshot
from services.gateway.src.downstream import FakeOrchestratorClient
from services.gateway.src.main import create_app
from services.gateway.src.models import (
    Approval,
    Conversation,
    Idea,
    IdeaVersion,
    Run,
    User,
    VerdictRecord,
)
from services.gateway.src.services.readiness import ReadinessService
from services.gateway.src.settings import Settings
from .test_services import FakeCacheRepository, HealthyCache, HealthyDatabase


class FakeGatewayRepository:
    def __init__(self) -> None:
        self.users: dict[str, User] = {}
        self.profiles: dict[str, ProfileSnapshot] = {}
        self.ideas: dict[str, Idea] = {}
        self.versions: dict[str, list[IdeaVersion]] = {}
        self.runs: dict[str, Run] = {}
        self.approvals: list[Approval] = []
        self.verdicts: dict[str, VerdictRecord] = {}

    def create_user(
        self, email: str, password_hash: str, user_id: str | None = None
    ) -> User:
        user = User(
            id=user_id or str(uuid4()),
            email=email,
            password_hash=password_hash,
            created_at=datetime.now(UTC),
        )
        self.users[user.id] = user
        return user

    def get_user(self, user_id: str) -> User | None:
        return self.users.get(user_id)

    def get_user_by_email(self, email: str) -> User | None:
        return next((user for user in self.users.values() if user.email == email), None)

    def get_profile(self, user_id: str) -> ProfileSnapshot | None:
        return self.profiles.get(user_id)

    def save_profile(self, profile: StudentProfile) -> ProfileSnapshot:
        current = self.profiles.get(profile.user_id)
        snapshot = ProfileSnapshot(
            profile=profile,
            profile_version=1 if current is None else current.profile_version + 1,
        )
        self.profiles[profile.user_id] = snapshot
        return snapshot

    def create_idea(
        self, user_id: str, title: str, source: Literal["own", "generated"]
    ) -> Idea:
        idea = Idea(
            id=str(uuid4()),
            user_id=user_id,
            title=title,
            source=source,
            created_at=datetime.now(UTC),
        )
        self.ideas[idea.id] = idea
        self.versions[idea.id] = []
        return idea

    def create_idea_version(self, idea_id: str, version: int, text: str) -> IdeaVersion:
        record = IdeaVersion(
            id=str(uuid4()),
            idea_id=idea_id,
            version=version,
            text=text,
            created_at=datetime.now(UTC),
        )
        self.versions.setdefault(idea_id, []).append(record)
        return record

    def save_verdict(
        self,
        version_id: str,
        verdict: str,
        score: float | None,
        confidence: float | None,
        payload: dict[str, Any],
        dimension_scores: Sequence[DimensionScore],
    ) -> VerdictRecord:
        del dimension_scores
        record = VerdictRecord(
            id=str(uuid4()),
            version_id=version_id,
            verdict=verdict,
            score=score,
            confidence=confidence,
            payload=payload,
        )
        self.verdicts[record.id] = record
        return record

    def create_run(
        self, user_id: str, kind: Literal["discover", "validate"], status: str
    ) -> Run:
        run = Run(
            id=str(uuid4()),
            user_id=user_id,
            kind=kind,
            status=status,
            cost_usd=0,
            result=None,
            created_at=datetime.now(UTC),
        )
        self.runs[run.id] = run
        return run

    def set_run_result(
        self, run_id: str, status: str, result: dict[str, object] | None
    ) -> Run:
        run = self.runs[run_id]
        run.status = status
        run.result = result
        return run

    def get_owned_run(self, run_id: str, user_id: str) -> Run | None:
        run = self.runs.get(run_id)
        return run if run and run.user_id == user_id else None

    def create_approval(self, run_id: str, action: str, decision: str) -> Approval:
        approval = Approval(
            id=str(uuid4()),
            run_id=run_id,
            action=action,
            decision=decision,
            created_at=datetime.now(UTC),
        )
        self.approvals.append(approval)
        return approval

    def save_conversation(
        self, idea_id: str, turns: list[dict[str, object]]
    ) -> Conversation:
        return Conversation(idea_id=idea_id, turns=turns)

    def get_owned_idea(self, idea_id: str, user_id: str) -> Idea | None:
        idea = self.ideas.get(idea_id)
        return idea if idea and idea.user_id == user_id else None

    def list_ideas(self, user_id: str) -> list[Idea]:
        return [idea for idea in self.ideas.values() if idea.user_id == user_id]

    def get_idea_versions(self, idea_id: str) -> list[IdeaVersion]:
        return self.versions.get(idea_id, [])

    def get_latest_verdict(self, idea_id: str) -> VerdictRecord | None:
        versions = self.get_idea_versions(idea_id)
        if not versions:
            return None
        last_version_id = versions[-1].id
        return next(
            (
                verdict
                for verdict in reversed(list(self.verdicts.values()))
                if verdict.version_id == last_version_id
            ),
            None,
        )


def settings(
    rate_limit: str = "60/minute", max_body_bytes: int = 1024 * 1024
) -> Settings:
    return Settings(
        database_url="postgresql+psycopg://user:password@db/gateway",
        redis_url="redis://cache:6379/0",
        cache_ttl_seconds=60,
        jwt_secret="test-secret-at-least-thirty-two-characters",
        jwt_expire_minutes=60,
        orchestrator_url="https://orchestrator.test",
        ui_origin="https://ui.test",
        rate_limit=rate_limit,
        max_body_bytes=max_body_bytes,
        fake_downstream=True,
        rubric_version="r1",
    )


@pytest.fixture
def dependencies() -> tuple[FakeGatewayRepository, FakeOrchestratorClient, FastAPI]:
    repository = FakeGatewayRepository()
    downstream = FakeOrchestratorClient()
    app = create_app(
        settings=settings(max_body_bytes=1024),
        repository=repository,
        cache_repository=FakeCacheRepository(),
        downstream=downstream,
        readiness=ReadinessService(HealthyDatabase(), HealthyCache()),
    )
    return repository, downstream, app


def register(client: TestClient, email: str) -> tuple[str, str]:
    response = client.post(
        "/auth/register", json={"email": email, "password": "safe-password-123"}
    )
    assert response.status_code == 200
    data = response.json()
    return data["access_token"], data["token_type"]


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def profile_body(user_id: str, *, hours: int = 10) -> dict[str, object]:
    return {
        "user_id": user_id,
        "skills": ["python"],
        "hours_per_week": hours,
        "weeks_available": 12,
        "team_size": 2,
        "compute": "laptop",
        "goal": "portfolio",
        "interests": ["education"],
    }


def test_register_login_wrong_password_and_protected_route(
    dependencies: tuple[FakeGatewayRepository, FakeOrchestratorClient, FastAPI],
) -> None:
    _, _, app = dependencies
    with TestClient(app) as client:
        token, token_type = register(client, "alice@example.test")
        assert token_type == "bearer"

        login = client.post(
            "/auth/login",
            json={"email": "alice@example.test", "password": "safe-password-123"},
        )
        wrong_password = client.post(
            "/auth/login",
            json={"email": "alice@example.test", "password": "incorrect-password"},
        )
        protected = client.get("/profile")

    assert login.status_code == 200
    assert wrong_password.status_code == 401
    assert protected.status_code == 401


def test_profile_get_update_increments_profile_version(
    dependencies: tuple[FakeGatewayRepository, FakeOrchestratorClient, FastAPI],
) -> None:
    _, _, app = dependencies
    with TestClient(app) as client:
        token, _ = register(client, "profile@example.test")
        headers = auth_header(token)
        assert client.get("/profile", headers=headers).status_code == 404

        first = client.put(
            "/profile", headers=headers, json=profile_body("profile-user")
        )
        assert first.status_code == 403
        user_id = client.get("/auth/whoami", headers=headers).json()["user_id"]
        first = client.put(
            "/profile", headers=headers, json=profile_body(user_id)
        )
        second = client.put(
            "/profile", headers=headers, json=profile_body(user_id, hours=14)
        )
        loaded = client.get("/profile", headers=headers)

    assert first.status_code == 200
    assert second.json()["profile_version"] == 2
    assert loaded.json()["profile"]["hours_per_week"] == 14


def test_foreign_run_and_idea_return_forbidden(
    dependencies: tuple[FakeGatewayRepository, FakeOrchestratorClient, FastAPI],
) -> None:
    repository, _, app = dependencies
    with TestClient(app) as client:
        token_a, _ = register(client, "a@example.test")
        token_b, _ = register(client, "b@example.test")
        user_b = client.get("/auth/whoami", headers=auth_header(token_b)).json()[
            "user_id"
        ]
        run_b = repository.create_run(user_b, "validate", "completed")
        idea_b = repository.create_idea(user_b, "Private idea", "own")

        run_response = client.get(
            f"/runs/{run_b.id}", headers=auth_header(token_a)
        )
        idea_response = client.get(
            f"/ideas/{idea_b.id}/versions", headers=auth_header(token_a)
        )

    assert run_response.status_code == 403
    assert idea_response.status_code == 403


def test_invalid_unknown_and_oversized_bodies(
    dependencies: tuple[FakeGatewayRepository, FakeOrchestratorClient, FastAPI],
) -> None:
    _, _, app = dependencies
    with TestClient(app) as client:
        token, _ = register(client, "validation@example.test")
        headers = auth_header(token)
        invalid = client.post("/discover", headers=headers, json={"query": ""})
        unknown = client.post(
            "/discover", headers=headers, json={"query": "ideas", "other": 1}
        )
        oversized = client.post(
            "/auth/register",
            content=b'{"email":"x@example.test","password":"' + b"x" * 1500 + b'"}',
            headers={"content-type": "application/json"},
        )

    assert invalid.status_code == 422
    assert unknown.status_code == 422
    assert oversized.status_code == 413


def test_rate_limit_returns_429() -> None:
    repository = FakeGatewayRepository()
    limited_app = create_app(
        settings=settings(rate_limit="1/minute"),
        repository=repository,
        cache_repository=FakeCacheRepository(),
        downstream=FakeOrchestratorClient(),
        readiness=ReadinessService(HealthyDatabase(), HealthyCache()),
    )
    with TestClient(limited_app) as client:
        register(client, "limited@example.test")
        limited = client.post(
            "/auth/register",
            json={"email": "other@example.test", "password": "safe-password-123"},
        )

    assert limited.status_code == 429


def test_discover_validate_events_and_approval(
    dependencies: tuple[FakeGatewayRepository, FakeOrchestratorClient, FastAPI],
) -> None:
    repository, downstream, app = dependencies
    with TestClient(app) as client:
        token, _ = register(client, "workflow@example.test")
        headers = auth_header(token)
        user_id = client.get("/auth/whoami", headers=headers).json()["user_id"]
        client.put("/profile", headers=headers, json=profile_body(user_id))
        discover = client.post(
            "/discover", headers=headers, json={"query": "education tools"}
        )
        run_id = discover.json()["run_id"]
        pending = client.get(f"/runs/{run_id}", headers=headers)
        approval = client.post(
            f"/runs/{run_id}/approve", headers=headers, json={"approve": True}
        )
        event_response = client.get(f"/runs/{run_id}/events", headers=headers)
        events = [
            json.loads(line.removeprefix("data: "))
            for line in event_response.text.splitlines()
            if line.startswith("data: ")
        ]
        finished = client.get(f"/runs/{run_id}", headers=headers)

    assert discover.status_code == 200
    assert pending.json()["status"] == "awaiting_approval"
    assert [event["type"] for event in events] == [
        "agent_started",
        "tool_call",
        "tool_call",
        "question",
        "spend",
        "spend",
        "approval_needed",
        "done",
    ]
    approval_event = next(event for event in events if event["type"] == "approval_needed")
    assert approval_event["detail"]["budget"] == 0.25
    assert approval.json()["accepted"] is True
    assert approval.json()["status"] == "running"
    assert finished.json()["status"] == "completed"
    assert repository.approvals[0].decision == "approved"
    assert len(downstream.forwarded) == 1


def test_validate_uses_canned_worked_example_and_metrics(
    dependencies: tuple[FakeGatewayRepository, FakeOrchestratorClient, FastAPI],
) -> None:
    _, downstream, app = dependencies
    with TestClient(app) as client:
        token, _ = register(client, "validate@example.test")
        headers = auth_header(token)
        user_id = client.get("/auth/whoami", headers=headers).json()["user_id"]
        client.put("/profile", headers=headers, json=profile_body(user_id))
        response = client.post(
            "/validate",
            headers=headers,
            json={"idea_text": "A student learning planner"},
        )
        run_id = response.json()["run_id"]
        run = client.get(f"/runs/{run_id}", headers=headers)
        metrics = client.get("/metrics")

    verdict = run.json()["result"]
    assert verdict["score"] == 70.5
    assert verdict["verdict"] == "GO"
    assert verdict["stability"] == "BORDERLINE"
    evidence = {item["evidence_id"]: item for item in verdict["evidence"]}
    cited_ids = {
        evidence_id
        for score in verdict["scores"]
        for evidence_id in score["evidence_ids"]
    }
    assert cited_ids == set(evidence)
    assert all(item["url"].startswith("https://") for item in evidence.values())
    assert {item["source"] for item in evidence.values()} == {
        "Hacker News",
        "GitHub",
        "Product Hunt",
    }
    assert all(
        score["reason"] and any(
            evidence_id in score["reason"] for evidence_id in score["evidence_ids"]
        )
        for score in verdict["scores"]
    )
    assert metrics.status_code == 200
    assert "gateway_requests_total" in metrics.text
    assert "gateway_request_duration_seconds" in metrics.text
    assert "gateway_approvals_total" in metrics.text
    assert "gateway_cache_hit_rate" in metrics.text
    assert len(downstream.forwarded) == 1


def test_ideas_challenge_whatif_and_compare(
    dependencies: tuple[FakeGatewayRepository, FakeOrchestratorClient, FastAPI],
) -> None:
    _, _, app = dependencies
    with TestClient(app) as client:
        token, _ = register(client, "ideas@example.test")
        headers = auth_header(token)
        user_id = client.get("/auth/whoami", headers=headers).json()["user_id"]
        client.put("/profile", headers=headers, json=profile_body(user_id))
        first = client.post(
            "/validate",
            headers=headers,
            json={"idea_text": "Study planner", "title": "Planner"},
        )
        first_run = first.json()["run_id"]
        idea_id = next(
            idea["id"] for idea in client.get("/ideas", headers=headers).json()
        )
        client.post(
            f"/runs/{first_run}/answer",
            headers=headers,
            json={"question_id": "q1", "answer": "Students"},
        )
        challenge = client.post(
            f"/ideas/{idea_id}/challenge",
            headers=headers,
            json={"claim_id": "card_0001#c1"},
        )
        defended = client.post(
            f"/ideas/{idea_id}/challenge",
            headers=headers,
            json={"claim_id": "card_0001#c2"},
        )
        whatif = client.post(
            f"/ideas/{idea_id}/whatif",
            headers=headers,
            json={"dimension": "competition", "new_score": 3.0},
        )
        versions = client.get(
            f"/ideas/{idea_id}/versions", headers=headers
        ).json()
        second = client.post(
            "/validate",
            headers=headers,
            json={"idea_text": "Study planner", "title": "Planner"},
        )
        second_idea_id = [
            idea["id"] for idea in client.get("/ideas", headers=headers).json()
        ][-1]
        comparison = client.get(
            "/compare",
            headers=headers,
            params={"a": idea_id, "b": second_idea_id},
        )

    assert challenge.status_code == 200
    assert challenge.json()["accepted"] is True
    assert challenge.json()["score_before"] == 3.5
    assert challenge.json()["score_after"] == 3.0
    assert challenge.json()["confidence_after"] == pytest.approx(0.8)
    assert "Objection accepted" in challenge.json()["reason"]
    assert defended.json()["accepted"] is False
    assert "Claim defended" in defended.json()["reason"]
    assert whatif.status_code == 200
    assert whatif.json()["version"] == 2
    assert whatif.json()["verdict"]["score"] == 73.5
    assert whatif.json()["verdict"]["stability"] == "STABLE"
    assert [version["version"] for version in versions] == [1, 2]
    assert second.json()["cache_hit"] is False
    assert comparison.status_code == 200
    assert set(comparison.json()["dimensions"]) == {
        "demand_pain",
        "competition",
        "differentiation",
        "feasibility",
        "risk",
        "learning",
    }


@pytest.mark.parametrize(
    ("idea_text", "verdict", "gate", "reason_fragment"),
    [
        ("Thin evidence for this niche", "INSUFFICIENT_EVIDENCE", "evidence", "2 sources on 1 platform"),
        ("A huge platform for all students", "NO-GO", "feasibility", "Needs 400h, you have 240h"),
        ("A pivot for student study groups", "PIVOT", None, None),
        ("A student learning planner", "GO", None, None),
    ],
)
def test_validate_fake_scenarios(
    idea_text: str,
    verdict: str,
    gate: str | None,
    reason_fragment: str | None,
    dependencies: tuple[FakeGatewayRepository, FakeOrchestratorClient, FastAPI],
) -> None:
    repository, _, app = dependencies
    with TestClient(app) as client:
        token, _ = register(client, f"{verdict.lower()}@example.test")
        headers = auth_header(token)
        user_id = client.get("/auth/whoami", headers=headers).json()["user_id"]
        client.put("/profile", headers=headers, json=profile_body(user_id))
        created = client.post(
            "/validate",
            headers=headers,
            json={"idea_text": idea_text, "title": idea_text},
        )
        run = client.get(f"/runs/{created.json()['run_id']}", headers=headers)

    result = run.json()["result"]
    assert result["verdict"] == verdict
    if gate is not None:
        assert result["gates"][gate] == "fail"
        assert reason_fragment in result["gate_reasons"][gate]
        assert result["scores"] == []
        assert result["score"] is None
        assert result["confidence"] is None
        saved = repository.get_latest_verdict(result["idea_id"])
        assert saved is not None
        assert saved.score is None
        assert saved.confidence is None
    if verdict == "PIVOT":
        assert result["what_would_make_go"]


def test_discovery_ideas_are_saved_for_history_and_compare(
    dependencies: tuple[FakeGatewayRepository, FakeOrchestratorClient, FastAPI],
) -> None:
    repository, _, app = dependencies
    with TestClient(app) as client:
        token, _ = register(client, "discovery@example.test")
        headers = auth_header(token)
        user_id = client.get("/auth/whoami", headers=headers).json()["user_id"]
        client.put("/profile", headers=headers, json=profile_body(user_id))
        response = client.post(
            "/discover", headers=headers, json={"query": "student tools"}
        )
        run = client.get(f"/runs/{response.json()['run_id']}", headers=headers).json()
        ideas = client.get("/ideas", headers=headers).json()
        versions = [
            client.get(f"/ideas/{idea['id']}/versions", headers=headers).json()
            for idea in ideas
        ]
        comparison = client.get(
            "/compare",
            headers=headers,
            params={"a": ideas[0]["id"], "b": ideas[1]["id"]},
        )

    results = run["result"]["ideas"]
    assert len(results) == 4
    assert len({idea["title"] for idea in results}) == 4
    assert all(idea["reason"] and len(idea["reason"]) <= 140 for idea in results)
    assert [idea["verdict"]["verdict"] for idea in results] == [
        "GO",
        "GO",
        "PIVOT",
        "NO-GO",
    ]
    assert results[0]["verdict"]["stability"] == "STABLE"
    assert results[1]["verdict"]["stability"] == "BORDERLINE"
    assert results[2]["verdict"]["what_would_make_go"]
    assert "400h" in results[3]["verdict"]["gate_reasons"]["feasibility"]
    assert len(ideas) == 4
    assert all(len(idea_versions) == 1 for idea_versions in versions)
    assert len(repository.verdicts) == 4
    assert comparison.status_code == 200


def test_declined_approval_ends_fake_run(
    dependencies: tuple[FakeGatewayRepository, FakeOrchestratorClient, FastAPI],
) -> None:
    _, _, app = dependencies
    with TestClient(app) as client:
        token, _ = register(client, "decline@example.test")
        headers = auth_header(token)
        user_id = client.get("/auth/whoami", headers=headers).json()["user_id"]
        client.put("/profile", headers=headers, json=profile_body(user_id))
        created = client.post(
            "/discover", headers=headers, json={"query": "student tools"}
        )
        run_id = created.json()["run_id"]
        declined = client.post(
            f"/runs/{run_id}/approve", headers=headers, json={"approve": False}
        )
        stream = client.get(f"/runs/{run_id}/events", headers=headers)
        run = client.get(f"/runs/{run_id}", headers=headers)

    events = [
        json.loads(line.removeprefix("data: "))
        for line in stream.text.splitlines()
        if line.startswith("data: ")
    ]
    assert declined.json()["status"] == "declined"
    assert events[-1]["detail"]["status"] == "declined"
    assert run.json()["status"] == "declined"


def test_cors_allows_only_configured_ui_origin(
    dependencies: tuple[FakeGatewayRepository, FakeOrchestratorClient, FastAPI],
) -> None:
    _, _, app = dependencies
    with TestClient(app) as client:
        allowed = client.options(
            "/profile",
            headers={
                "Origin": "https://ui.test",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        rejected = client.options(
            "/profile",
            headers={
                "Origin": "https://untrusted.test",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert allowed.status_code == 204
    assert allowed.headers["access-control-allow-origin"] == "https://ui.test"
    assert rejected.status_code == 400
