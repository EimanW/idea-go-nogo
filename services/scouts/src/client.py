"""M5 is the only upstream called by Scout and the acquisition job."""

from contextvars import ContextVar
import os
from typing import Protocol

import httpx
from pydantic import ValidationError

from schemas.acquisition import SearchRequest, SearchResponse

TOOLS_URL = "http://tools:8000"
SCOUTS_URL = "http://scouts:8000"
BUDGET_HEADERS: ContextVar[dict[str, str] | None] = ContextVar("budget_headers", default=None)


class SearchClient(Protocol):
    async def search(self, request: SearchRequest) -> SearchResponse: ...


def tools_url() -> str:
    return os.getenv("TOOLS_URL", TOOLS_URL)


def internal_client(url: str, timeout: float = 24) -> httpx.AsyncClient:
    parsed = httpx.URL(url)
    if parsed.scheme not in {"http", "https"} or not parsed.host or parsed.userinfo:
        raise ValueError("invalid internal service URL")
    return httpx.AsyncClient(
        base_url=parsed, timeout=timeout, follow_redirects=False, trust_env=False,
        limits=httpx.Limits(max_connections=12, max_keepalive_connections=8),
    )


class ToolClient:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def search(self, request: SearchRequest) -> SearchResponse:
        try:
            response = await self.client.post(
                "/search", json=request.model_dump(mode="json"), headers=BUDGET_HEADERS.get(),
            )
            response.raise_for_status()
            result = SearchResponse.model_validate_json(response.content)
            if (
                result.source != request.source or len(result.records) > request.limit
                or any(record.source != request.source for record in result.records)
                or (result.next_page is not None and result.next_page != request.page + 1)
            ):
                return SearchResponse(source=request.source, status="malformed")
            return result
        except httpx.TimeoutException:
            return SearchResponse(source=request.source, status="timeout")
        except httpx.HTTPError:
            return SearchResponse(source=request.source, status="unavailable")
        except ValidationError:
            return SearchResponse(source=request.source, status="malformed")

    async def ready(self) -> bool:
        try:
            response = await self.client.get("/ready", timeout=2)
            return response.status_code == 200
        except httpx.HTTPError:
            return False
