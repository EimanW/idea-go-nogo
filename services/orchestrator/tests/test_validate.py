import asyncio
from datetime import UTC, datetime
import json
from pathlib import Path

import httpx

from schemas import EvidenceItem, StudentProfile
from services.agentops.src.budget import RunLimits
from services.agentops.src.trace import TraceStore
from services.orchestrator.src.models import ValidateStart
from services.orchestrator.src.runner import Supervisor
from services.orchestrator.src.state import Run
from services.verdict.src.config import load_config
from services.verdict.src.engine import calculate_verdict
from services.verdict.src.models import VerdictRequest


def stub_response(request: httpx.Request) -> httpx.Response:
    payload = json.loads(request.content)
    if request.url.path == "/search":
        return httpx.Response(200, json={"evidence": []})
    if request.url.path == "/scout":
        evidence = [EvidenceItem(
            evidence_id=f"card_{i}#c0", card_id=f"card_{i}",
            quote="Students use printed study room schedules because network access is limited.",
            url=f"https://example.org/material/{i}", source=source,
            retrieved_at=datetime(2026, 7, 1, tzinfo=UTC),
        ).model_dump(mode="json") for i, source in enumerate(["github", "hackernews", "stackexchange"])]
        return httpx.Response(200, json={
            "evidence": evidence, "sufficient": True, "status": "ok", "sources": {},
        })
    if request.url.path == "/score":
        return httpx.Response(200, json={
            "score": 4, "confidence": 0.9, "evidence_ids": [payload["evidence"][0]["evidence_id"]],
            "reason": "Printed study room schedules help when network access is limited.",
            "rubric_version": payload["rubric"], "model": "recorded-m10",
        })
    if request.url.path == "/verdict":
        verdict = calculate_verdict(VerdictRequest.model_validate(payload), load_config())
        return httpx.Response(200, json=verdict.model_dump(mode="json"))
    raise AssertionError(request.url)


def idea(run_id: str, profile_version: int = 1) -> ValidateStart:
    return ValidateStart(
        run_id=run_id, user_id="student", idea_id="idea-1", title="Offline study room schedules",
        idea_text="Students can view room schedules while offline.", profile_version=profile_version,
        profile=StudentProfile(
            user_id="student", skills=["Python"], hours_per_week=8, weeks_available=8,
            team_size=1, compute="laptop", goal="course_project", interests=["student tools"],
        ),
    )


async def wait_for(run: Run, state: str) -> None:
    async with asyncio.timeout(3):
        while run.status != state:
            if run.status in {"completed", "declined", "error"}:
                raise AssertionError(run.snapshot())
            await asyncio.sleep(0)


def test_validate_states_decline_and_selective_cache(tmp_path: Path) -> None:
    async def check() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(stub_response)) as client:
            engine = Supervisor(
                client, {k: f"http://{k}" for k in ("scouts", "scorer", "verdict", "kb")},
                RunLimits.load(Path("config/orchestration.json")), TraceStore(tmp_path),
                {"prompts": "v1", "rubrics": "v1"},
            )
            declined = engine.start(idea("declined"))
            await wait_for(declined, "awaiting_answer")
            declined.submit_answer("audience", "Students on a campus with limited network access")
            await wait_for(declined, "awaiting_approval")
            assert not any(row.kind == "tool_call" for row in engine.traces.read("declined"))
            declined.submit_approval(False)
            assert declined.task
            await declined.task
            assert declined.status == "declined"

            run = engine.start(idea("first"))
            await wait_for(run, "awaiting_answer")
            run.submit_answer("audience", "Students on a campus with limited network access")
            await wait_for(run, "awaiting_approval")
            run.submit_approval(True)
            assert run.task
            await run.task
            assert run.status == "completed", run.snapshot()
            assert run.result and run.result["verdict"] == "GO" and len(run.result["scores"]) == 6  # type: ignore[arg-type]

            for run_id, version in [("cache", 1), ("profile-changed", 2)]:
                rerun = engine.start(idea(run_id, version))
                await wait_for(rerun, "awaiting_answer")
                rerun.submit_answer("audience", "Students on a campus with limited network access")
                assert rerun.task
                await rerun.task
                assert rerun.status == "completed", rerun.snapshot()
                records = engine.traces.read(run_id)
                assert any(row.agent == "retrieval" and row.cache_hit for row in records)
                assert any(row.agent == "validators" and row.cache_hit for row in records) == (version == 1)
                assert not any(row.kind == "tool_call" and row.tool == "scouts" for row in records)

    asyncio.run(check())


def test_discover_keeps_cited_ideas_when_approved_allowance_runs_out(tmp_path: Path) -> None:
    from services.orchestrator.src.models import DiscoverStart

    async def check() -> None:
        limits = RunLimits.load(Path("config/orchestration.json"))
        limits.extension.tokens = 24_000
        async with httpx.AsyncClient(transport=httpx.MockTransport(stub_response)) as client:
            engine = Supervisor(
                client, {k: f"http://{k}" for k in ("scouts", "scorer", "verdict")},
                limits, TraceStore(tmp_path),
                {"prompts": "v1", "rubrics": "v1"},
            )
            run = engine.start(DiscoverStart(run_id="discover", user_id="student",
                                            query="Study room", profile=idea("unused").profile))
            await wait_for(run, "awaiting_approval")
            run.submit_approval(True)
            assert run.task
            await run.task
            assert run.status == "completed", run.snapshot()
            assert run.result is not None
            items = run.result["ideas"]
            assert isinstance(items, list) and len(items) == 3
            assert "allowance" in str(run.result.get("reason"))
            assert any(row.output.get("budget_stop") for row in engine.traces.read("discover"))
            for item in items:
                assert item["gap_evidence_ids"]
                assert item["verdict"]["run_id"] == "discover"

    asyncio.run(check())


def test_challenge_routes_unsupported_citation_to_m11_once(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        response = stub_response(request)
        if request.url.path != "/score":
            return response
        body = response.json()
        if body["rubric_version"] == "demand_pain@v1":
            body["reason"] = "Nine laboratories reported a hardware procurement issue."
        return httpx.Response(200, json=body)

    async def check() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            engine = Supervisor(
                client, {key: f"http://{key}" for key in ("scouts", "scorer", "verdict", "kb")},
                RunLimits.load(Path("config/orchestration.json")), TraceStore(tmp_path),
                {"prompts": "v1", "rubrics": "v1"},
            )
            run = engine.start(idea("challenge"))
            await wait_for(run, "awaiting_answer")
            run.submit_answer("audience", "Students without campus connectivity")
            await wait_for(run, "awaiting_approval")
            run.submit_approval(True)
            assert run.task
            await run.task
            assert run.status == "completed"
            result = await engine.challenge("idea-1", "card_0#c0", version=2, run_id="challenge")
            assert result["accepted"] is True
            assert result["score_before"] == 4 and result["score_after"] == 3.5
            repeated = await engine.challenge("idea-1", "card_0#c0", version=3, run_id="challenge")
            assert repeated["accepted"] is False
            assert any("challenge" in row.output for row in engine.traces.read("challenge"))

    asyncio.run(check())
