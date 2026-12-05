import pytest
from fastapi.testclient import TestClient
from redis import RedisError
from sqlalchemy.exc import OperationalError

from schemas import StudentProfile
from services.gateway.src.domain import ProfileSnapshot
from services.gateway.src.repositories.interfaces import (
    CacheRepository,
    ProfileRepository,
)
from services.gateway.src.services.cache import VerdictCacheService
from services.gateway.src.services.profile import ProfileService
from services.gateway.src.services.readiness import ReadinessService
from services.gateway.src.settings import Settings


class FakeProfileRepository:
    def __init__(self) -> None:
        self.saved: ProfileSnapshot | None = None

    def get_profile(self, user_id: str) -> ProfileSnapshot | None:
        if self.saved is None or self.saved.profile.user_id != user_id:
            return None
        return self.saved

    def save_profile(self, profile: StudentProfile) -> ProfileSnapshot:
        version = 1 if self.saved is None else self.saved.profile_version + 1
        self.saved = ProfileSnapshot(profile=profile, profile_version=version)
        return self.saved


class FakeCacheRepository:
    def __init__(self) -> None:
        self.values: dict[str, dict[str, object]] = {}
        self.ttls: dict[str, int] = {}

    def get_json(self, key: str) -> dict[str, object] | None:
        return self.values.get(key)

    def set_json(
        self, key: str, value: dict[str, object], ttl_seconds: int
    ) -> None:
        self.values[key] = value
        self.ttls[key] = ttl_seconds


class HealthyDatabase:
    def check_connection(self) -> None:
        return None


class HealthyCache:
    def ping(self) -> bool:
        return True


class UnavailableDatabase:
    def check_connection(self) -> None:
        raise OperationalError("SELECT 1", {}, OSError("database unavailable"))


class UnavailableCache:
    def ping(self) -> bool:
        raise RedisError("redis unavailable")


def make_profile(
    *,
    user_id: str = "user-1",
    hours_per_week: float = 10,
) -> StudentProfile:
    return StudentProfile(
        user_id=user_id,
        skills=["python"],
        hours_per_week=hours_per_week,
        weeks_available=12,
        team_size=2,
        compute="laptop",
        goal="portfolio",
        interests=["education"],
    )


def test_profile_service_increments_versions_with_fake_repository() -> None:
    service = ProfileService(FakeProfileRepository())
    first = service.update_profile("user-1", make_profile())
    changed = make_profile(hours_per_week=12)
    second = service.update_profile("user-1", changed)
    third = service.update_profile("user-1", changed)

    assert first.profile_version == 1
    assert second.profile_version == 2
    assert third.profile_version == 3
    assert service.get_profile("user-1") == third


def test_profile_service_rejects_mismatched_user_id() -> None:
    service = ProfileService(FakeProfileRepository())

    with pytest.raises(ValueError, match="must match"):
        service.update_profile("other-user", make_profile())


def test_profile_version_change_uses_a_new_verdict_cache_key() -> None:
    profiles: ProfileRepository = FakeProfileRepository()
    cache_repository: CacheRepository = FakeCacheRepository()
    profile_service = ProfileService(profiles)
    cache_service = VerdictCacheService(cache_repository, ttl_seconds=120)
    idea_text = "A learning planner"

    old_profile = profile_service.update_profile("user-1", make_profile())
    cache_service.set_verdict(
        idea_text, old_profile.profile_version, "rubric-v1", {"verdict": "GO"}
    )
    old_result = cache_service.get_verdict(
        idea_text, old_profile.profile_version, "rubric-v1"
    )
    new_profile = profile_service.update_profile(
        "user-1", make_profile(hours_per_week=15)
    )
    new_result = cache_service.get_verdict(
        idea_text, new_profile.profile_version, "rubric-v1"
    )

    assert old_result.cache_hit is True
    assert old_result.payload == {"verdict": "GO"}
    assert new_profile.profile_version == old_profile.profile_version + 1
    assert new_result.cache_hit is False
    assert new_result.payload is None
    assert cache_service.verdict_key(
        idea_text, old_profile.profile_version, "rubric-v1"
    ) != cache_service.verdict_key(
        idea_text, new_profile.profile_version, "rubric-v1"
    )


def test_cache_returns_hit_flag_and_applies_ttl_to_verdict_and_retrieval() -> None:
    repository = FakeCacheRepository()
    cache = VerdictCacheService(repository, ttl_seconds=45)

    assert cache.get_retrieval("student projects").cache_hit is False
    cache.set_retrieval("student projects", {"items": ["idea-1"]})
    result = cache.get_retrieval("student projects")
    cache.set_verdict("idea text", 1, "rubric-v1", {"verdict": "PIVOT"})
    verdict_result = cache.get_verdict("idea text", 1, "rubric-v1")

    assert result.cache_hit is True
    assert result.payload == {"items": ["idea-1"]}
    assert verdict_result.cache_hit is True
    assert verdict_result.payload == {"verdict": "PIVOT"}
    assert set(repository.ttls.values()) == {45}


def test_cache_rejects_non_positive_ttl() -> None:
    with pytest.raises(ValueError, match="at least one"):
        VerdictCacheService(FakeCacheRepository(), ttl_seconds=0)


def test_readiness_checks_both_dependencies() -> None:
    ready = ReadinessService(HealthyDatabase(), HealthyCache()).check()
    not_ready = ReadinessService(
        UnavailableDatabase(), UnavailableCache()
    ).check()

    assert ready.ready is True
    assert ready.database is True
    assert ready.redis is True
    assert not_ready.ready is False
    assert not_ready.database is False
    assert not_ready.redis is False


def test_ready_endpoint_reports_unavailable_dependencies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://user:pass@127.0.0.1:1/gateway?connect_timeout=1",
    )
    monkeypatch.setenv(
        "REDIS_URL",
        "redis://127.0.0.1:1/0?socket_connect_timeout=0.1",
    )
    monkeypatch.setenv("CACHE_TTL_SECONDS", "60")
    monkeypatch.setenv("JWT_SECRET", "test-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "60")
    monkeypatch.setenv("ORCHESTRATOR_URL", "https://orchestrator.test")
    monkeypatch.setenv("UI_ORIGIN", "https://ui.test")
    monkeypatch.setenv("RATE_LIMIT", "60/minute")
    monkeypatch.setenv("MAX_BODY_BYTES", "1048576")
    monkeypatch.setenv("FAKE_DOWNSTREAM", "true")
    monkeypatch.setenv("RUBRIC_VERSION", "r1")

    from services.gateway.src.main import create_app

    app = create_app()

    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "database": "unavailable",
        "redis": "unavailable",
    }


def test_settings_are_loaded_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@db/test")
    monkeypatch.setenv("REDIS_URL", "redis://cache:6379/0")
    monkeypatch.setenv("CACHE_TTL_SECONDS", "360")
    monkeypatch.setenv("JWT_SECRET", "test-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "60")
    monkeypatch.setenv("ORCHESTRATOR_URL", "https://orchestrator.test")
    monkeypatch.setenv("UI_ORIGIN", "https://ui.test")
    monkeypatch.setenv("RATE_LIMIT", "60/minute")
    monkeypatch.setenv("MAX_BODY_BYTES", "1048576")
    monkeypatch.setenv("FAKE_DOWNSTREAM", "true")
    monkeypatch.setenv("RUBRIC_VERSION", "r1")
    monkeypatch.setenv("RUN_BUDGET_USD", "1.75")

    settings = Settings.from_env()

    assert settings.database_url.endswith("/test")
    assert settings.redis_url == "redis://cache:6379/0"
    assert settings.cache_ttl_seconds == 360
    assert settings.run_budget_usd == 1.75


def test_settings_reject_missing_or_invalid_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("REDIS_URL", "redis://cache:6379/0")
    monkeypatch.setenv("CACHE_TTL_SECONDS", "300")
    monkeypatch.setenv("JWT_SECRET", "test-secret-at-least-thirty-two-characters")
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "60")
    monkeypatch.setenv("ORCHESTRATOR_URL", "https://orchestrator.test")
    monkeypatch.setenv("UI_ORIGIN", "https://ui.test")
    monkeypatch.setenv("RATE_LIMIT", "60/minute")
    monkeypatch.setenv("MAX_BODY_BYTES", "1048576")
    monkeypatch.setenv("FAKE_DOWNSTREAM", "true")
    monkeypatch.setenv("RUBRIC_VERSION", "r1")
    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings.from_env()

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@db/test")
    monkeypatch.setenv("CACHE_TTL_SECONDS", "not-an-integer")
    with pytest.raises(ValueError, match="must be an integer"):
        Settings.from_env()
