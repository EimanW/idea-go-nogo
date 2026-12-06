from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
import json
import os
from typing import Literal, cast

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
import httpx

from schemas import TraceRecord, Verdict
from services.agentops.src.budget import RunLimits
from services.agentops.src.registry import versions
from services.agentops.src.trace import TraceStore, Tracer
from services.critic.src.check import CheckRequest, CheckedClaim, InputRejected, check_claims

from .models import Answer, Approval, Challenge, DiscoverStart, ValidateStart, WhatIf
from .runner import Supervisor
from .state import Run, TERMINAL

ROOT = Path(__file__).resolve().parents[3]


def create_app(supervisor: Supervisor | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(trust_env=False) as client:
            active = supervisor or Supervisor(
                client, {
                    key: url.rstrip("/") for key in ("scouts", "kb", "scorer", "verdict")
                    if (url := os.environ.get(f"{key.upper()}_URL"))
                },
                RunLimits.load(Path(os.getenv("ORCHESTRATION_CONFIG", ROOT / "config/orchestration.json"))),
                TraceStore(Path(os.getenv("TRACE_DIR", ROOT / "traces"))),
                versions(ROOT), cache_ttl=int(os.getenv("CACHE_TTL_SECONDS", "300")),
            )
            app.state.supervisor = active
            yield
            for run in active.runs.values():
                if run.task is not None and not run.task.done():
                    run.task.cancel()

    app = FastAPI(title="Idea orchestration", lifespan=lifespan)

    def engine() -> Supervisor:
        return cast(Supervisor, app.state.supervisor)

    def current(run_id: str) -> Run:
        run = engine().runs.get(run_id)
        if run is None:
            raise HTTPException(404, "Run not found")
        return run

    def records(run_id: str) -> list[TraceRecord]:
        try:
            rows = engine().traces.read(run_id)
        except ValueError as exc:
            raise HTTPException(404, "Run not found") from exc
        if not rows:
            raise HTTPException(404, "Run not found")
        return rows

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    async def ready() -> dict[str, str]:
        try:
            engine().traces.root.mkdir(parents=True, exist_ok=True)
            if not os.access(engine().traces.root, os.W_OK):
                raise OSError("Trace directory is read-only")
        except OSError as exc:
            raise HTTPException(503, "Trace storage unavailable") from exc
        return {"status": "ready"}

    def start(payload: ValidateStart | DiscoverStart) -> dict[str, object]:
        try:
            return engine().start(payload).snapshot()
        except InputRejected as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc

    @app.post("/runs/validate", status_code=202)
    async def start_validate(payload: ValidateStart) -> dict[str, object]:
        return start(payload)

    @app.post("/runs/discover", status_code=202)
    async def start_discover(payload: DiscoverStart) -> dict[str, object]:
        return start(payload)

    @app.get("/runs/{run_id}")
    async def get_run(run_id: str) -> dict[str, object]:
        if run_id in engine().runs:
            return current(run_id).snapshot()
        rows = records(run_id)
        terminal = next((row for row in reversed(rows)
                         if row.agent == "supervisor" and row.output.get("status") in TERMINAL), None)
        return {
            "run_id": run_id, "kind": rows[0].input.get("kind"), "cost_usd": 0,
            "status": terminal.output["status"] if terminal else "error",
            "result": terminal.output["result"] if terminal else {"reason": "Run interrupted by restart."},
        }

    @app.get("/runs/{run_id}/events")
    async def events(run_id: str) -> StreamingResponse:
        if run_id in engine().runs:
            return StreamingResponse(current(run_id).stream(), media_type="text/event-stream")
        snapshot = await get_run(run_id)

        async def archived() -> AsyncIterator[str]:
            event = {
                "type": "error" if snapshot["status"] == "error" else "done",
                "agent": "supervisor", "detail": snapshot, "cost_usd_total": snapshot["cost_usd"],
                "ts": datetime.now(UTC).isoformat(),
            }
            yield f"data: {json.dumps(event)}\n\n"

        return StreamingResponse(archived(), media_type="text/event-stream")

    @app.post("/runs/{run_id}/answer")
    async def answer(run_id: str, payload: Answer) -> dict[str, object]:
        run = current(run_id)
        try:
            run.submit_answer(payload.question_id, payload.answer)
        except InputRejected as exc:
            run.trace.record("critic", parent=run.root, output={"blocked_input": True}, error="InputRejected")
            raise HTTPException(422, str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"run_id": run_id, "question_id": payload.question_id, "accepted": True}

    @app.post("/runs/{run_id}/approve")
    async def approve(run_id: str, payload: Approval) -> dict[str, object]:
        try:
            current(run_id).submit_approval(payload.approve)
        except LookupError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"run_id": run_id, "accepted": payload.approve,
                "status": "running" if payload.approve else "declined"}

    @app.post("/check")
    async def check(payload: CheckRequest, run_id: str | None = None) -> dict[str, list[CheckedClaim]]:
        checked = check_claims(payload)
        if run_id is not None:
            records(run_id)
            Tracer(engine().traces, run_id, engine().versions).record(
                "critic", output={"claim_checks": [item.model_dump(mode="json") for item in checked]},
            )
        return {"claims": checked}

    @app.post("/ideas/{idea_id}/challenge")
    async def challenge(idea_id: str, payload: Challenge, run_id: str | None = None) -> dict[str, object]:
        try:
            return await engine().challenge(idea_id, payload.claim_id, payload.version, run_id)
        except LookupError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/ideas/{idea_id}/whatif")
    async def whatif(idea_id: str, payload: WhatIf, run_id: str | None = None) -> Verdict:
        try:
            return await engine().whatif(idea_id, payload, run_id)
        except LookupError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/trace", status_code=201)
    async def append_trace(payload: TraceRecord) -> dict[str, Literal[True]]:
        try:
            engine().traces.append(payload)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"saved": True}

    @app.get("/runs/{run_id}/trace")
    async def get_trace(run_id: str) -> list[TraceRecord]:
        return records(run_id)

    return app


app = create_app()
