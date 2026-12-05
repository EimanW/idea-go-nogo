import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    redis_url: str
    cache_ttl_seconds: int

    @classmethod
    def from_env(cls) -> "Settings":
        database_url = os.environ.get("DATABASE_URL")
        redis_url = os.environ.get("REDIS_URL")
        ttl_value = os.environ.get("CACHE_TTL_SECONDS")
        if not database_url:
            raise ValueError("DATABASE_URL must be set")
        if not redis_url:
            raise ValueError("REDIS_URL must be set")
        if not ttl_value:
            raise ValueError("CACHE_TTL_SECONDS must be set")
        try:
            cache_ttl_seconds = int(ttl_value)
        except ValueError as exc:
            raise ValueError("CACHE_TTL_SECONDS must be an integer") from exc
        if cache_ttl_seconds < 1:
            raise ValueError("CACHE_TTL_SECONDS must be at least one")
        return cls(
            database_url=database_url,
            redis_url=redis_url,
            cache_ttl_seconds=cache_ttl_seconds,
        )
