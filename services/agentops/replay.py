"""Re-run a stored supervisor request against its recorded HTTP responses."""

import argparse
import asyncio
from collections import defaultdict, deque
from datetime import datetime
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import httpx
from pydantic import TypeAdapter

from schemas import DimensionScore, EvidenceItem, TraceRecord
from services.orchestrator.src.models import DiscoverStart, ValidateStart
from services.orchestrator.src.runner import Supervisor
from services.orchestrator.src.state import TERMINAL

from .src.budget import RunLimits
from .src.trace import TraceStore


def key(
    service: str, method: object, path: object, payload: object, params: object,
) -> str:
    return json.dumps((service, method, path, payload, params or {}), sort_keys=True)


class RecordedResponses:
    def __init__(self, records: list[TraceRecord]) -> None:
        self.pending: dict[str, deque[TraceRecord]] = defaultdict(deque)
        self.used = 0
        for row in records:
            if row.kind not in {"tool_call", "llm_call"} or row.error == "UnconfiguredService":
                continue
            if row.tool is None:
                continue
            params = row.input.get("params")
            if isinstance(params, dict):
                params = {name: str(value) for name, value in params.items()}
            fingerprint = key(
                row.tool, row.input.get("method"), row.input.get("path"),
                row.input.get("payload"), params,
            )
            self.pending[fingerprint].append(row)

    def respond(self, request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content) if request.content else None
        fingerprint = key(request.url.host, request.method, request.url.path, payload, dict(request.url.params))
        queue = self.pending.get(fingerprint)
        if not queue:
            raise AssertionError(f"No recorded response for {request.method} {request.url.host}{request.url.path}")
        row = queue.popleft()
        self.used += 1
        if row.error == "TimeoutError":
            raise TimeoutError()
        if row.error in {"ReadTimeout", "ConnectTimeout", "PoolTimeout", "WriteTimeout"}:
            raise httpx.ReadTimeout("recorded timeout", request=request)
        if row.error == "HTTPStatusError":
            status = row.input.get("response_status")
            return httpx.Response(status if isinstance(status, int) else 503, json=row.output)
        if row.error == "JSONDecodeError":
            return httpx.Response(200, text="recorded invalid JSON")
        if row.error and not row.output and row.error != "ValidationError":
            raise httpx.ConnectError("recorded transport failure", request=request)
        return httpx.Response(200, json=row.output)


def prime_caches(engine: Supervisor, rows: list[TraceRecord]) -> None:
    for row in rows:
        cache_key = row.output.get("cache_key")
        if not row.cache_hit or not isinstance(cache_key, str):
            continue
        if row.agent == "retrieval":
            items = TypeAdapter(list[EvidenceItem]).validate_python(row.output["evidence"])
            growth = row.output.get("growth")
            engine.evidence_cache[cache_key] = (
                monotonic(), items, growth if isinstance(growth, (float, int)) else None,
            )
        if row.agent == "validators":
            scores = TypeAdapter(list[DimensionScore]).validate_python(row.output["scores"])
            engine.score_cache[cache_key] = (monotonic(), scores)


async def replay(run_id: str, stored: TraceStore) -> dict[str, object]:
    records = stored.read(run_id)
    if not records:
        raise ValueError("Run trace not found")
    root = records[0]
    terminal_index = next((i for i, row in enumerate(records)
                           if row.agent == "supervisor" and row.output.get("status") in TERMINAL), None)
    if terminal_index is None:
        raise ValueError("Run has no terminal state to replay")
    rows = records[:terminal_index + 1]
    expected = rows[-1].output
    saved_input = root.input["request"]
    time = datetime.fromisoformat(str(root.input["clock"]))
    versions = TypeAdapter(dict[str, str]).validate_python(root.input["versions"])
    limits = RunLimits.model_validate(root.input["limits"])
    payload = (ValidateStart.model_validate(saved_input) if root.input.get("kind") == "validate"
               else DiscoverStart.model_validate(saved_input))
    services = root.input.get("services") or sorted({
        row.tool for row in rows if row.tool and row.error != "UnconfiguredService"
    })
    urls = {service: f"http://{service}" for service in TypeAdapter(list[str]).validate_python(services)}
    answers = deque(str(row.output["answer"]) for row in rows if row.agent == "supervisor" and "answer" in row.output)
    approvals = deque(bool(row.output["approval"]) for row in rows if row.agent == "supervisor" and "approval" in row.output)
    responses = RecordedResponses(rows)
    with TemporaryDirectory() as directory:
        async with httpx.AsyncClient(transport=httpx.MockTransport(responses.respond)) as client:
            engine = Supervisor(client, urls, limits, TraceStore(Path(directory)), versions)
            prime_caches(engine, rows)
            run = engine.start(payload, now=time)
            async with asyncio.timeout(15):
                while run.status not in TERMINAL:
                    if run.status == "awaiting_answer" and run.answer is not None and not run.answer.done():
                        if not answers:
                            run.answer.set_exception(TimeoutError())
                        else:
                            run.submit_answer("audience", answers.popleft())
                    if run.status == "awaiting_approval" and run.approval is not None and not run.approval.done():
                        if not approvals:
                            run.approval.set_exception(TimeoutError())
                        else:
                            run.submit_approval(approvals.popleft())
                    await asyncio.sleep(0.001)
                if run.task is not None:
                    await run.task
            if (run.status, run.result) != (expected["status"], expected["result"]):
                raise ValueError("Replay diverged from the recorded state or result")
            if answers or approvals or any(responses.pending.values()):
                raise ValueError("Replay left recorded inputs or responses unused")
            return {"run_id": run_id, "status": run.status, "responses_replayed": responses.used,
                    "result": run.result}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id")
    parser.add_argument("--trace-dir", type=Path, default=Path(os.getenv("TRACE_DIR", "traces")))
    args = parser.parse_args()
    print(json.dumps(asyncio.run(replay(args.run_id, TraceStore(args.trace_dir))), indent=2))


if __name__ == "__main__":
    main()
