"""Rate limiting, pinned HTTPS transport, response validation and Redis caching."""

import asyncio
import hashlib
import json
import logging
import os
import time
import zlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import ceil
from typing import Any, Protocol

import httpx
from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from schemas.acquisition import SearchRequest, SearchResponse, SearchStatus, Source

from .connectors import parse_page, search_params, unsigned
from .security import (
    AGENT,
    ENDPOINTS,
    BlockedDestination,
    Resolver,
    pin_destination,
    resolve,
    validate_destination,
)

LOG = logging.getLogger("acquisition.m5")
MAX_BODY_BYTES = 1_048_576
INTERVALS = {Source.HACKERNEWS: 1.0, Source.GITHUB: 7.0, Source.STACKEXCHANGE: 2.0}
ATTEMPTS = 3
MAX_INLINE_BACKOFF = 3.0
MIN_QUOTA = 2


class Cache(Protocol):
    async def get(self, key: str) -> str | None: ...
    async def put(self, key: str, value: str, ttl: int) -> None: ...
    async def ready(self) -> bool: ...


class RedisCache:
    def __init__(self, client: Redis) -> None:
        self.client = client

    async def get(self, key: str) -> str | None:
        value = await self.client.get(key)
        return value if isinstance(value, str) else None

    async def put(self, key: str, value: str, ttl: int) -> None:
        await self.client.set(key, value, ex=ttl)

    async def ready(self) -> bool:
        try:
            return bool(await self.client.ping())
        except (RedisError, OSError):
            return False


@dataclass
class SourceLimit:
    lock: asyncio.Lock
    next_request: float = 0
    provider_backoff: float = 0


class ProviderFailure(Exception):
    def __init__(
        self, status: SearchStatus, retry: bool = False, delay: float = 0,
        quota: int | None = None,
    ) -> None:
        super().__init__(status)
        self.status = status
        self.retry = retry
        self.delay = delay
        self.quota = quota


def retry_after(headers: httpx.Headers) -> float:
    value = headers.get("Retry-After", "").strip()
    if value.isascii() and value.isdigit():
        return float(min(int(value[:10]), 31_536_000))
    if value:
        try:
            parsed: datetime = parsedate_to_datetime(value)
            return max(0.0, (parsed.astimezone(UTC) - datetime.now(UTC)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            pass
    return 0


def numeric_header(headers: httpx.Headers, name: str) -> int | None:
    value = headers.get(name, "")
    return int(value) if value.isascii() and value.isdigit() and len(value) <= 12 else None


async def read_json(response: httpx.Response) -> dict[str, Any]:
    if response.headers.get("content-type", "").split(";")[0].strip().lower() not in {
        "application/json", "application/vnd.github+json",
    }:
        raise ProviderFailure("malformed")
    length = numeric_header(response.headers, "Content-Length")
    if length is not None and length > MAX_BODY_BYTES:
        raise ProviderFailure("malformed")
    encoding = response.headers.get("Content-Encoding", "identity").lower()
    if encoding not in {"identity", "gzip"}:
        raise ProviderFailure("malformed")
    if response.is_stream_consumed:
        data = response.content
        if len(data) > MAX_BODY_BYTES:
            raise ProviderFailure("malformed")
    else:
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS) if encoding == "gzip" else None
        body = bytearray()
        raw_size = 0
        async for chunk in response.aiter_raw():
            raw_size += len(chunk)
            if raw_size > MAX_BODY_BYTES:
                raise ProviderFailure("malformed")
            body += decoder.decompress(chunk, MAX_BODY_BYTES + 1 - len(body)) if decoder else chunk
            if len(body) > MAX_BODY_BYTES:
                raise ProviderFailure("malformed")
        if decoder is not None and (not decoder.eof or decoder.unused_data):
            raise ProviderFailure("malformed")
        data = bytes(body)
    payload = json.loads(data)
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed")
    return payload


class ToolService:
    def __init__(
        self, clients: dict[Source, httpx.AsyncClient], cache: Cache,
        ttl: int = 300, resolver: Resolver = resolve, timeout: float = 5.0,
        github_token: str = "", stack_key: str = "",
    ) -> None:
        self.clients = clients
        self.cache = cache
        self.ttl = ttl
        self.resolver = resolver
        self.timeout = timeout
        self.github_token = github_token
        self.stack_key = stack_key
        self.limits = {source: SourceLimit(asyncio.Lock()) for source in Source}
        self.slots = asyncio.Semaphore(3)
        # A fixed set prevents concurrent cache misses for the same query without an unbounded map.
        self.cache_locks = [asyncio.Lock() for _ in range(32)]

    @classmethod
    @asynccontextmanager
    async def runtime(cls) -> AsyncIterator["ToolService"]:
        # httpx exception messages include request URLs. Keep them out of runtime logs.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        ttl = max(60, min(86_400, int(os.getenv("TOOLS_CACHE_TTL_SECONDS", "300"))))
        redis = Redis.from_url(
            os.getenv("REDIS_URL", "redis://redis:6379/0"), decode_responses=True,
            socket_connect_timeout=1.0, socket_timeout=1.0,
        )
        clients = {
            source: httpx.AsyncClient(trust_env=False, follow_redirects=False)
            for source in Source
        }
        try:
            yield cls(
                clients, RedisCache(redis), ttl=ttl,
                github_token=os.getenv("GITHUB_TOKEN", "")
                if os.getenv("TOOLS_USE_GITHUB_TOKEN") == "1" else "",
                stack_key=os.getenv("TOOLS_STACKEXCHANGE_KEY", ""),
            )
        finally:
            await asyncio.gather(*(item.aclose() for item in clients.values()))
            await redis.aclose()

    async def search(self, request: SearchRequest) -> SearchResponse:
        started = time.monotonic()
        try:
            async with asyncio.timeout(22):
                result = await self._cached_search(request)
        except TimeoutError:
            result = SearchResponse(source=request.source, status="timeout")
        LOG.info(json.dumps({
            "event": "source_search", "source": request.source.value, "status": result.status,
            "page": request.page, "count": len(result.records), "cache_hit": result.cache_hit,
            "attempts": result.attempts, "dropped": result.dropped,
            "sanitized": sum(bool(record.provenance.changes) for record in result.records),
            "quota_remaining": result.quota_remaining,
            "retry_after_seconds": result.retry_after_seconds,
            "latency_ms": round((time.monotonic() - started) * 1000),
        }))
        return result

    async def _cached_search(self, request: SearchRequest) -> SearchResponse:
        digest = hashlib.sha256(request.model_dump_json().encode()).hexdigest()
        key = f"m5:v1:{digest}"
        async with self.cache_locks[int(digest[:2], 16) % len(self.cache_locks)]:
            try:
                cached = await self.cache.get(key)
                if cached is not None:
                    result = SearchResponse.model_validate_json(cached)
                    if result.source == request.source and result.status in {"ok", "empty"}:
                        # A cache hit makes no outbound attempt and carries no current quota signal.
                        return result.model_copy(update={
                            "cache_hit": True, "attempts": 0, "retry_after_seconds": None,
                            "quota_remaining": None,
                        })
            except (RedisError, OSError, ValidationError):
                LOG.warning('{"event":"cache_read_failed"}')
            result = await self._retry(request)
            if result.status in {"ok", "empty"}:
                try:
                    await self.cache.put(key, result.model_dump_json(), self.ttl)
                except (RedisError, OSError):
                    LOG.warning('{"event":"cache_write_failed"}')
            return result

    async def _retry(self, request: SearchRequest) -> SearchResponse:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                result = await self._limited_request(request)
                result.attempts = attempt
                return result
            except (TimeoutError, httpx.TimeoutException):
                error = ProviderFailure("timeout", retry=True)
            except (OSError, httpx.TransportError):
                error = ProviderFailure("unavailable", retry=True)
            except BlockedDestination:
                error = ProviderFailure("blocked")
            except (ValueError, zlib.error, RecursionError):
                error = ProviderFailure("malformed")
            except ProviderFailure as exc:
                error = exc
            if not error.retry or attempt == ATTEMPTS or error.delay > MAX_INLINE_BACKOFF:
                return SearchResponse(
                    source=request.source, status=error.status, attempts=attempt,
                    retry_after_seconds=ceil(error.delay) if error.delay else None,
                    quota_remaining=error.quota,
                )
            await asyncio.sleep(max(0.25 * 2 ** (attempt - 1), error.delay))
        raise AssertionError("retry loop did not finish")

    async def _limited_request(self, request: SearchRequest) -> SearchResponse:
        limit = self.limits[request.source]
        async with limit.lock:
            now = time.monotonic()
            if limit.provider_backoff > now:
                raise ProviderFailure("rate_limited", delay=limit.provider_backoff - now)
            await asyncio.sleep(max(0, limit.next_request - now))
            async with self.slots:
                limit.next_request = time.monotonic() + INTERVALS[request.source]
                async with asyncio.timeout(self.timeout):
                    return await self._request(request, limit)

    async def _request(self, request: SearchRequest, limit: SourceLimit) -> SearchResponse:
        source = request.source
        url = httpx.URL(ENDPOINTS[source], params=search_params(request))
        if source == Source.STACKEXCHANGE and self.stack_key:
            url = url.copy_add_param("key", self.stack_key)
        pinned = await pin_destination(source, url, self.resolver)
        headers = {
            "Host": url.host, "User-Agent": AGENT, "Accept": "application/json",
            "Accept-Encoding": "gzip, identity",
        }
        if source == Source.GITHUB:
            headers["X-GitHub-Api-Version"] = "2022-11-28"
            if self.github_token:
                headers["Authorization"] = f"Bearer {self.github_token}"
        async with self.clients[source].stream(
            "GET", pinned, headers=headers, extensions={"sni_hostname": url.host},
            follow_redirects=False,
        ) as response:
            if 300 <= response.status_code < 400:
                # Revalidate the destination and refuse the redirect. API routes are stable.
                validate_destination(source, url.join(response.headers.get("Location", "")))
                raise BlockedDestination

            remaining = numeric_header(response.headers, "X-RateLimit-Remaining")
            delay = retry_after(response.headers)
            if source == Source.STACKEXCHANGE and response.status_code >= 400:
                try:
                    error_payload = await read_json(response)
                except (ProviderFailure, ValueError, zlib.error, RecursionError):
                    error_payload = {}
                delay = max(delay, self._stack_cooldown(error_payload, limit))
                remaining = unsigned(error_payload.get("quota_remaining"))
            else:
                error_payload = {}
            if source == Source.GITHUB and response.status_code == 403 and remaining != 0 and not delay:
                try:
                    error_payload = await read_json(response)
                except (ProviderFailure, ValueError, zlib.error, RecursionError):
                    pass
                message = error_payload.get("message")
                if isinstance(message, str) and "secondary rate limit" in message.casefold():
                    delay = 60
            reset = numeric_header(response.headers, "X-RateLimit-Reset")
            if remaining == 0 and reset is not None:
                delay = max(delay, reset - time.time())
            rate_limited = response.status_code == 429 or error_payload.get("error_id") == 502 or (
                response.status_code == 403 and (remaining == 0 or delay > 0)
            )
            if rate_limited or response.status_code >= 500:
                if rate_limited and not delay:
                    delay = 60 if source == Source.GITHUB else 2
                limit.provider_backoff = time.monotonic() + delay
                raise ProviderFailure(
                    "rate_limited" if rate_limited else "unavailable",
                    retry=True, delay=delay, quota=remaining,
                )
            if response.status_code != 200:
                raise ProviderFailure("rejected")

            payload = await read_json(response)
            if source == Source.STACKEXCHANGE:
                delay = self._stack_cooldown(payload, limit)
            if "error_id" in payload and source == Source.STACKEXCHANGE:
                raise ProviderFailure("rate_limited" if delay else "rejected", delay=delay)
            result = parse_page(request, payload)
            if source == Source.GITHUB:
                result.quota_remaining = remaining
                if remaining == 0:
                    limit.provider_backoff = time.monotonic() + max(1, delay or 60)
            result.retry_after_seconds = ceil(delay) if delay else None
            return result

    @staticmethod
    def _stack_cooldown(payload: dict[str, Any], limit: SourceLimit) -> float:
        delay = float(unsigned(payload.get("backoff")) or 0)
        remaining = unsigned(payload.get("quota_remaining"))
        if remaining is not None and remaining < MIN_QUOTA:
            # Daily quota reset time is not supplied. Stop and leave the remaining quota untouched.
            delay = max(delay, 86_400)
        if delay:
            limit.provider_backoff = time.monotonic() + delay
        return delay
