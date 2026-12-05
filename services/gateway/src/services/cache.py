from dataclasses import dataclass
from hashlib import sha256

from ..repositories.interfaces import CacheRepository


@dataclass(frozen=True)
class CacheResult:
    payload: dict[str, object] | None
    cache_hit: bool


class VerdictCacheService:
    def __init__(self, repository: CacheRepository, ttl_seconds: int) -> None:
        if ttl_seconds < 1:
            raise ValueError("cache TTL must be at least one second")
        self._repository = repository
        self._ttl_seconds = ttl_seconds

    @staticmethod
    def idea_hash(idea_text: str) -> str:
        return sha256(idea_text.encode("utf-8")).hexdigest()

    @classmethod
    def verdict_key(
        cls, idea_text: str, profile_version: int, rubric_version: str
    ) -> str:
        return (
            f"verdict:{cls.idea_hash(idea_text)}:"
            f"{profile_version}:{rubric_version}"
        )

    @staticmethod
    def retrieval_key(query: str) -> str:
        query_hash = sha256(query.encode("utf-8")).hexdigest()
        return f"retrieval:{query_hash}"

    def get_verdict(
        self, idea_text: str, profile_version: int, rubric_version: str
    ) -> CacheResult:
        payload = self._repository.get_json(
            self.verdict_key(idea_text, profile_version, rubric_version)
        )
        return CacheResult(payload=payload, cache_hit=payload is not None)

    def set_verdict(
        self,
        idea_text: str,
        profile_version: int,
        rubric_version: str,
        payload: dict[str, object],
    ) -> None:
        self._repository.set_json(
            self.verdict_key(idea_text, profile_version, rubric_version),
            payload,
            self._ttl_seconds,
        )

    def get_retrieval(self, query: str) -> CacheResult:
        payload = self._repository.get_json(self.retrieval_key(query))
        return CacheResult(payload=payload, cache_hit=payload is not None)

    def set_retrieval(self, query: str, payload: dict[str, object]) -> None:
        self._repository.set_json(
            self.retrieval_key(query), payload, self._ttl_seconds
        )
