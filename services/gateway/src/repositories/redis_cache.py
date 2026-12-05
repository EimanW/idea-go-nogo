import json
from typing import cast

from redis import Redis


class RedisCacheRepository:
    def __init__(self, redis_url: str) -> None:
        self.client: Redis = Redis.from_url(redis_url, decode_responses=True)

    def ping(self) -> bool:
        return bool(self.client.ping())

    def get_json(self, key: str) -> dict[str, object] | None:
        encoded = cast(str | bytes | bytearray | None, self.client.get(key))
        if encoded is None:
            return None
        value = json.loads(encoded)
        if not isinstance(value, dict):
            raise ValueError(f"Cached value for {key} must be a JSON object")
        return cast(dict[str, object], value)

    def set_json(
        self, key: str, value: dict[str, object], ttl_seconds: int
    ) -> None:
        stored = self.client.set(
            key, json.dumps(value, separators=(",", ":"), sort_keys=True), ex=ttl_seconds
        )
        if not stored:
            raise RuntimeError(f"Redis did not store cache value for {key}")

    def close(self) -> None:
        self.client.close()
