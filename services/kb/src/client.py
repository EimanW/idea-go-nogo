"""HTTP compatibility calls for callers in independently deployed modules."""

import os

import httpx

from schemas.models import EvidenceItem

from .contracts import SearchRequest, SearchResponse


def base_url() -> str:
    return os.environ["KB_URL"].rstrip("/")


def search(query: str, k: int = 5) -> list[EvidenceItem]:
    body = SearchRequest(query=query, k=k)
    response = httpx.post(f"{base_url()}/search", json=body.model_dump(mode="json"), timeout=8.0)
    response.raise_for_status()
    return SearchResponse.model_validate(response.json()).evidence


async def search_async(query: str, k: int = 5) -> list[EvidenceItem]:
    body = SearchRequest(query=query, k=k)
    async with httpx.AsyncClient(timeout=8.0) as client:
        response = await client.post(f"{base_url()}/search", json=body.model_dump(mode="json"))
        response.raise_for_status()
    return SearchResponse.model_validate(response.json()).evidence
