import asyncio
import inspect
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from schemas.acquisition import (
    Provenance, ScoutRequest, ScoutResponse, SearchRequest, SearchResponse, Source, SourceRecord,
)
from schemas.models import EvidenceItem
from services.scouts.src import scout as module
from services.scouts.src.client import ToolClient
from services.scouts.src.collect import Bounds, collect
from services.scouts.src.main import create_app
from services.scouts.src.scout import ScoutService, queries, ranking, scout

IDEA = ScoutRequest(idea_title="Student Project Management", description="Task planner collaboration for teams")


def record(source: Source, identifier: str, related_url: str | None = None) -> SourceRecord:
    return SourceRecord(
        card_id=f"card_{source}_{identifier}", source=source, source_id=identifier,
        title="Student project management", summary="Task planner for team collaboration.",
        canonical_url=f"https://{source}.example.org/{identifier}", tags=["planning"],
        published_at=datetime.now(UTC), fetched_at=datetime.now(UTC), content_hash="example",
        provenance=Provenance(endpoint="https://api.example.org/", related_url=related_url),
    )


class FakeTools:
    def __init__(self, available: set[Source]) -> None:
        self.available = available
        self.calls: list[SearchRequest] = []
        self.concurrent = self.maximum = 0

    async def search(self, request: SearchRequest) -> SearchResponse:
        self.calls.append(request)
        self.concurrent += 1
        self.maximum = max(self.maximum, self.concurrent)
        await asyncio.sleep(0)
        self.concurrent -= 1
        if request.source not in self.available:
            return SearchResponse(source=request.source, status="timeout")
        return SearchResponse(
            source=request.source, status="ok",
            records=[record(request.source, str(index)) for index in range(request.limit)],
        )


@pytest.mark.parametrize(("available", "expected"), [
    (set(Source), "ok"), ({Source.GITHUB, Source.HACKERNEWS}, "partial"),
    ({Source.GITHUB}, "insufficient"), (set(), "unavailable"),
])
def test_multisource_bounded_parallel_with_partial_failure(available: set[Source], expected: str) -> None:
    tools = FakeTools(available)
    result = asyncio.run(ScoutService(tools, concurrency=3).acquire(IDEA))
    assert {request.source for request in tools.calls} == set(Source)
    assert len(queries(IDEA)) == 2 and len(tools.calls) == 6
    assert tools.maximum == 3
    assert result.status == expected
    assert result.sufficient is (len(available) >= 2)
    assert len(result.evidence) <= 10
    assert len({item.evidence_id for item in result.evidence}) == len(result.evidence)
    assert all(isinstance(item, EvidenceItem) for item in result.evidence)
    if result.sufficient:
        assert len(result.evidence) >= 3 and len({item.source for item in result.evidence}) >= 2


def test_url_and_provider_deduplication_preserves_independence() -> None:
    repo = record(Source.GITHUB, "1").model_copy(update={"canonical_url": "https://github.com/Org/Project"})
    crosspost = record(Source.HACKERNEWS, "2", "https://www.github.com/org/project.git/?utm_source=test")
    duplicate = repo.model_copy(update={"canonical_url": "https://github.com/other/project"})
    unrelated = record(Source.HACKERNEWS, "3").model_copy(update={
        "title": "Astronomy News", "summary": "Jupiter", "tags": [],
    })
    assert ranking(IDEA, [repo, crosspost, duplicate, unrelated]) == [repo]


def test_internal_wire_contract_and_compatibility(monkeypatch: pytest.MonkeyPatch) -> None:
    assert list(inspect.signature(scout).parameters) == ["idea_title", "description"]
    assert inspect.signature(scout).return_annotation == list[EvidenceItem]

    def m5(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/ready":
            return httpx.Response(200)
        body = SearchRequest.model_validate_json(request.content)
        return httpx.Response(200, json=SearchResponse(
            source=body.source, status="ok", records=[record(body.source, "1")],
        ).model_dump(mode="json"))

    transport = httpx.MockTransport(m5)
    with TestClient(create_app(ToolClient(httpx.AsyncClient(
        base_url="http://tools", transport=transport,
    )))) as client:
        assert client.get("/ready").status_code == 200
        assert client.post("/scout", json={"idea_title": "", "description": ""}).status_code == 422
        response = client.post("/scout", json=IDEA.model_dump())
        result = ScoutResponse.model_validate(response.json())
        assert result.sufficient

    def m4(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/scout"
        assert ScoutRequest.model_validate_json(request.content) == IDEA
        return httpx.Response(200, content=result.model_dump_json())

    def client_factory(url: str, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=url, timeout=timeout, transport=httpx.MockTransport(m4))

    monkeypatch.setattr(module, "internal_client", client_factory)
    assert asyncio.run(scout(IDEA.idea_title, IDEA.description)) == result.evidence


def test_collector_persists_checkpoints_and_resumes(tmp_path: Path) -> None:
    source = Source.HACKERNEWS
    base = SearchRequest(source=source, query="project management")

    class Paginated:
        def __init__(self, fail_second: bool) -> None:
            self.fail_second = fail_second
            self.pages: list[int] = []

        async def search(self, request: SearchRequest) -> SearchResponse:
            self.pages.append(request.page)
            if request.page == 2 and self.fail_second:
                return SearchResponse(source=source, status="timeout")
            return SearchResponse(
                source=source, status="ok", records=[
                    record(source, "1"), record(source, str(request.page + 1)),
                ], next_page=2 if request.page == 1 else None,
            )

    first = Paginated(True)
    assert not asyncio.run(collect(first, [base], tmp_path, Bounds(3, 10, 10)))
    assert first.pages == [1, 2]
    assert (tmp_path / "records.jsonl").is_file()
    second = Paginated(False)
    assert asyncio.run(collect(second, [base], tmp_path, Bounds(3, 10, 10)))
    assert second.pages == [2]
    output = [
        SourceRecord.model_validate_json(line)
        for line in (tmp_path / "records.jsonl").read_text().splitlines()
    ]
    assert len(output) == 3
    assert json.loads((tmp_path / "statistics.json").read_bytes())["records"] == {"hackernews": 3}
    third = Paginated(False)
    assert asyncio.run(collect(third, [base], tmp_path, Bounds(3, 10, 10)))
    assert not third.pages


def test_tool_client_rejects_a_mismatched_provider() -> None:
    def send(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"source": "github", "status": "ok"})

    async def run() -> None:
        async with httpx.AsyncClient(base_url="http://tools", transport=httpx.MockTransport(send)) as client:
            result = await ToolClient(client).search(SearchRequest(source=Source.HACKERNEWS, query="planner"))
            assert result.status == "malformed" and result.source == Source.HACKERNEWS

    asyncio.run(run())


def test_orchestrator_page_allowance_caps_and_propagates_on_demand_requests() -> None:
    from fastapi.testclient import TestClient

    from services.scouts.src.client import ToolClient
    from services.scouts.src.main import create_app

    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        payload = json.loads(request.content)
        return httpx.Response(200, json={"source": payload["source"], "status": "empty"})

    tools = httpx.AsyncClient(base_url="http://tools", transport=httpx.MockTransport(respond))
    with TestClient(create_app(ToolClient(tools))) as app:
        result = app.post("/scout", json=IDEA.model_dump(mode="json"), headers={
            "X-Run-Id": "budget-test", "X-Page-Budget": "2", "X-Token-Budget": "0",
            "X-Cost-Budget-Usd": "0",
        })
    assert result.status_code == 200
    assert len(requests) == 2
    assert all(request.headers["X-Run-Id"] == "budget-test" for request in requests)
    assert all(request.headers["X-Page-Budget"] == "2" for request in requests)
    asyncio.run(tools.aclose())
