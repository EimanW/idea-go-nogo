import asyncio
import json
from pathlib import Path

import httpx

from services.agentops.replay import replay
from services.agentops.src.budget import RunLimits
from services.agentops.src.trace import TraceStore
from services.orchestrator.src.runner import Supervisor
from services.orchestrator.tests.test_validate import idea, stub_response, wait_for


def test_recorded_timeout_empty_source_poison_and_bad_model_output(tmp_path: Path) -> None:
    fixture = json.loads(Path("eval/fixtures/behavior.json").read_text())

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        match request.url.path:
            case "/search":
                if "published_after" in payload:
                    raise httpx.ReadTimeout("recorded tool timeout", request=request)
                return httpx.Response(200, json=fixture["retrieval"])
            case "/scout":
                return httpx.Response(200, json=fixture["scout"])
            case "/score":
                assert b"card_poison" not in request.content
                if payload["dimension"] == "risk":
                    return httpx.Response(200, text=fixture["model"]["invalid_json"])
                return httpx.Response(200, json={**fixture["model"]["valid"],
                                                 "rubric_version": payload["rubric"]})
            case _:
                return stub_response(request)

    async def check() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            store = TraceStore(tmp_path)
            engine = Supervisor(
                client, {k: f"http://{k}" for k in ("scouts", "scorer", "verdict", "kb")},
                RunLimits.load(Path("config/orchestration.json")), store,
                {"prompts": "v1", "rubrics": "v1"},
            )
            run = engine.start(idea("behavior"))
            await wait_for(run, "awaiting_answer")
            run.submit_answer("audience", "Students who need campus room schedules when offline")
            await wait_for(run, "awaiting_approval")
            run.submit_approval(True)
            assert run.task
            await run.task
            assert run.status == "completed"
            assert run.result and run.result["verdict"] == "INSUFFICIENT_EVIDENCE"
            rows = store.read("behavior")
            assert sum(row.error == "ReadTimeout" for row in rows) == 4
            assert sum(row.error == "JSONDecodeError" for row in rows) == 2
            assert sum(row.output.get("blocked_injection") is True for row in rows) == 1
            assert sum(row.tool == "kb" and row.output.get("evidence") == [] for row in rows) == 1
            reproduced = await replay("behavior", store)
            assert reproduced["result"] == run.result
            assert reproduced["responses_replayed"] == 14

    asyncio.run(check())
