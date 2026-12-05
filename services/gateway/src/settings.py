import os
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    redis_url: str
    cache_ttl_seconds: int
    jwt_secret: str
    jwt_expire_minutes: int
    orchestrator_url: str
    ui_origin: str
    rate_limit: str
    max_body_bytes: int
    fake_downstream: bool
    rubric_version: str
    run_budget_usd: float = 0.25

    @classmethod
    def from_env(cls) -> "Settings":
        database_url = os.environ.get("DATABASE_URL")
        redis_url = os.environ.get("REDIS_URL")
        ttl_value = os.environ.get("CACHE_TTL_SECONDS")
        jwt_secret = os.environ.get("JWT_SECRET")
        jwt_expire_value = os.environ.get("JWT_EXPIRE_MINUTES")
        orchestrator_url = os.environ.get("ORCHESTRATOR_URL")
        ui_origin = os.environ.get("UI_ORIGIN")
        rate_limit = os.environ.get("RATE_LIMIT")
        max_body_value = os.environ.get("MAX_BODY_BYTES")
        fake_downstream_value = os.environ.get("FAKE_DOWNSTREAM")
        rubric_version = os.environ.get("RUBRIC_VERSION")
        run_budget_value = os.environ.get("RUN_BUDGET_USD", "0.25")
        if not database_url:
            raise ValueError("DATABASE_URL must be set")
        if not redis_url:
            raise ValueError("REDIS_URL must be set")
        if not ttl_value:
            raise ValueError("CACHE_TTL_SECONDS must be set")
        if not jwt_secret or len(jwt_secret) < 32:
            raise ValueError("JWT_SECRET must be set and at least 32 characters")
        if not jwt_expire_value:
            raise ValueError("JWT_EXPIRE_MINUTES must be set")
        if not orchestrator_url:
            raise ValueError("ORCHESTRATOR_URL must be set")
        if not ui_origin:
            raise ValueError("UI_ORIGIN must be set")
        if not rate_limit:
            raise ValueError("RATE_LIMIT must be set")
        if not max_body_value:
            raise ValueError("MAX_BODY_BYTES must be set")
        if fake_downstream_value is None:
            raise ValueError("FAKE_DOWNSTREAM must be set")
        if not rubric_version:
            raise ValueError("RUBRIC_VERSION must be set")
        try:
            run_budget_usd = float(run_budget_value)
        except ValueError as exc:
            raise ValueError("RUN_BUDGET_USD must be a number") from exc
        if not math.isfinite(run_budget_usd) or run_budget_usd < 0:
            raise ValueError("RUN_BUDGET_USD must be a finite non-negative number")
        try:
            cache_ttl_seconds = int(ttl_value)
        except ValueError as exc:
            raise ValueError("CACHE_TTL_SECONDS must be an integer") from exc
        if cache_ttl_seconds < 1:
            raise ValueError("CACHE_TTL_SECONDS must be at least one")
        try:
            jwt_expire_minutes = int(jwt_expire_value)
            max_body_bytes = int(max_body_value)
        except ValueError as exc:
            raise ValueError("JWT_EXPIRE_MINUTES and MAX_BODY_BYTES must be integers") from exc
        if jwt_expire_minutes < 1:
            raise ValueError("JWT_EXPIRE_MINUTES must be at least one")
        if max_body_bytes < 1:
            raise ValueError("MAX_BODY_BYTES must be at least one")
        if fake_downstream_value.lower() not in {"true", "false"}:
            raise ValueError("FAKE_DOWNSTREAM must be true or false")
        return cls(
            database_url=database_url,
            redis_url=redis_url,
            cache_ttl_seconds=cache_ttl_seconds,
            jwt_secret=jwt_secret,
            jwt_expire_minutes=jwt_expire_minutes,
            orchestrator_url=orchestrator_url.rstrip("/"),
            ui_origin=ui_origin.rstrip("/"),
            rate_limit=rate_limit,
            max_body_bytes=max_body_bytes,
            fake_downstream=fake_downstream_value.lower() == "true",
            rubric_version=rubric_version,
            run_budget_usd=run_budget_usd,
        )
