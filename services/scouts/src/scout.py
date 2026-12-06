"""On-demand evidence ranking and the orchestrator compatibility interface."""

import asyncio
import json
import logging
import os
import re
from collections import Counter
from typing import Literal

import httpx

from schemas.acquisition import (
    ScoutRequest,
    ScoutResponse,
    SearchRequest,
    SearchResponse,
    Source,
    SourceMetrics,
    SourceRecord,
)
from schemas.models import EvidenceItem

from .client import SCOUTS_URL, SearchClient, internal_client
from .identity import url_identity

LOG = logging.getLogger("acquisition.m4")
STOP = set(
    """a about across all an and are as at be because build built but by can could
    do does done easy for from get had has have how i in into is it its make many
    might more my need new of on one or our out project should so some than that
    their them then there these they this to tool use used users using want was
    we were what when where which who will with would you your app idea system""".split()
)


def terms(value: str) -> list[str]:
    value = re.sub(r"https?://\S+|\S+@\S+|\b\w{25,}\b", " ", value.casefold())
    return [
        word for word in re.findall(r"[^\W_]{2,}", value)
        if word not in STOP and not word.isnumeric()
    ]


def queries(idea: ScoutRequest) -> list[str]:
    title_words = list(dict.fromkeys(terms(idea.idea_title)))
    description_words = terms(idea.description)
    description_ranked = Counter(description_words).most_common()
    candidates = [
        " ".join(title_words[:6]),
        " ".join(word for word, _ in description_ranked[:3]),
    ]
    if len(description_ranked) < 2:
        candidates[1] = " ".join(dict.fromkeys(title_words[:2] + description_words[:2]))
    return list(dict.fromkeys(query for query in candidates if len(query) >= 2))


def ranking(idea: ScoutRequest, records: list[SourceRecord]) -> list[SourceRecord]:
    title_words = set(terms(idea.idea_title))
    description_words = set(terms(idea.description))
    scored: list[tuple[int, SourceRecord]] = []
    for record in records:
        name = set(terms(record.title))
        body = set(terms(" ".join([record.summary, *record.tags])))
        matching = (name | body) & (title_words | description_words)
        if not matching or (len(title_words | description_words) >= 3 and len(matching) < 2):
            continue
        score = (
            5 * len(name & title_words) + 3 * len(body & title_words)
            + 2 * len(name & (description_words - title_words))
            + len(body & (description_words - title_words))
        )
        scored.append((score, record))
    ordered = [record for _, record in sorted(scored, key=lambda row: (-row[0], row[1].card_id))]
    unique: list[SourceRecord] = []
    identities = set()
    urls: set[str] = set()
    for record in ordered:
        identity = (record.source, record.source_id)
        record_urls = {url_identity(record.canonical_url)}
        related = record.provenance.related_url
        if related:
            record_urls.add(url_identity(related))
        if identity not in identities and not record_urls & urls:
            unique.append(record)
            identities.add(identity)
            urls.update(record_urls)
    if not unique:
        return []
    # Reserve the best independent result from another platform when one exists.
    alternate = next((item for item in unique if item.source != unique[0].source), None)
    if alternate is not None:
        unique.remove(alternate)
        unique.insert(1, alternate)
    return unique[:10]


class ScoutService:
    def __init__(self, client: SearchClient, concurrency: int = 6) -> None:
        self.client = client
        self.slots = asyncio.Semaphore(concurrency)

    async def _search(self, request: SearchRequest) -> SearchResponse:
        async with self.slots:
            return await self.client.search(request)

    async def acquire(self, idea: ScoutRequest, *, page_limit: int = 6) -> ScoutResponse:
        requests = [
            SearchRequest(source=source, query=query, limit=8)
            for query in queries(idea)
            for source in Source
        ]
        results = await asyncio.gather(*(self._search(request) for request in requests[:page_limit]))
        metrics = {source: SourceMetrics() for source in Source}
        candidates = []
        for page in results:
            source = metrics[page.source]
            source.requests += 1
            if page.status in {"ok", "empty"}:
                source.successful += 1
                source.empty += page.status == "empty"
            else:
                source.failed += 1
            source.cache_hits += page.cache_hit
            source.candidates += len(page.records)
            candidates.extend(page.records)
        selected = ranking(idea, candidates)
        enough = len(selected) >= 3 and len({record.source for record in selected}) >= 2
        status: Literal["ok", "partial", "insufficient", "unavailable"]
        if requests and not any(source.successful for source in metrics.values()):
            status = "unavailable"
        elif not enough:
            status = "insufficient"
        elif any(source.failed for source in metrics.values()):
            status = "partial"
        else:
            status = "ok"
        result = ScoutResponse(
            evidence=[record.as_evidence() for record in selected],
            sufficient=enough, status=status, sources=metrics,
        )
        LOG.info(json.dumps({
            "event": "scout_acquisition", "status": status, "evidence": len(result.evidence),
            "sources": {source.value: item.model_dump() for source, item in metrics.items()},
        }))
        return result


async def scout(idea_title: str, description: str) -> list[EvidenceItem]:
    """Fetch citations from M4 for the orchestrator's existing Python call."""
    try:
        body = ScoutRequest(idea_title=idea_title, description=description)
        async with internal_client(os.getenv("SCOUTS_URL", SCOUTS_URL), timeout=52) as client:
            response = await client.post("/scout", json=body.model_dump(mode="json"))
            response.raise_for_status()
            return ScoutResponse.model_validate_json(response.content).evidence
    except (httpx.HTTPError, ValueError) as exc:
        LOG.warning(json.dumps({"event": "scout_client_failed", "error_type": type(exc).__name__}))
        return []
