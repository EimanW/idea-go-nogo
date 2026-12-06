import asyncio
from collections.abc import Awaitable, Callable
from contextlib import nullcontext
import json
from time import perf_counter
from typing import Literal, TypeVar

import httpx

from .budget import Allowance, Budget
from .trace import Tracer

T = TypeVar("T")
EventSink = Callable[[str, str, dict[str, object]], None]


def object_body(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


class Calls:
    def __init__(
        self, client: httpx.AsyncClient, urls: dict[str, str],
        budget: Budget, trace: Tracer, emit: EventSink,
        reserve: Callable[[Allowance], Awaitable[None]] | None = None,
        model_slots: asyncio.Semaphore | None = None,
    ) -> None:
        self.client = client
        self.urls = urls
        self.budget = budget
        self.trace = trace
        self.emit = emit
        self.reserve = reserve
        self.model_slots = model_slots

    async def request(
        self, agent: str, service: str, path: str, parse: Callable[[dict[str, object]], T],
        *, parent: str, payload: dict[str, object] | None = None,
        params: dict[str, str | int] | None = None, pages: int = 0, model: bool = False,
    ) -> T | None:
        limits = self.budget.limits
        kind: Literal["llm_call", "tool_call"] = "llm_call" if model else "tool_call"
        method = "GET" if payload is None else "POST"
        inputs: dict[str, object] = {
            "method": method, "path": path, "payload": payload, "params": params, "pages": pages,
        }
        url = self.urls.get(service)
        if not url:
            self.trace.record(agent, kind=kind, tool=service, inputs=inputs, parent=parent,
                              error="UnconfiguredService")
            return None
        # The currently supported M10 backend is local. It has a 2048-token context and
        # can retry internally. Reserve both contexts plus output, before sending a request.
        in_tokens = len(json.dumps(payload, ensure_ascii=False).encode()) if model else None
        reserved_tokens = max(4096, 2 * (in_tokens or 0)) + 440 if model else 0
        timeout = limits.model_timeout_seconds if model else limits.tool_timeout_seconds
        for attempt in range(limits.retries + 1):
            allowance = Allowance(steps=1, pages=pages, tokens=reserved_tokens)
            if self.reserve is None:
                self.budget.reserve(allowance)
            else:
                await self.reserve(allowance)
            slot = self.model_slots if model and self.model_slots is not None else nullcontext()
            async with slot:
                self.emit(kind, agent, {"tool": service, "path": path, "attempt": attempt + 1})
                started = perf_counter()
                body: dict[str, object] = {}
                error = None
                response_status = None
                try:
                    async with asyncio.timeout(timeout):
                        async with self.client.stream(
                            method, f"{url}{path}", json=payload, params=params, timeout=timeout,
                            headers={
                                "X-Run-Id": self.trace.run_id,
                                "X-Page-Budget": str(pages),
                                "X-Token-Budget": str(reserved_tokens),
                                "X-Cost-Budget-Usd": "0",
                            },
                        ) as response:
                            response_status = response.status_code
                            response.raise_for_status()
                            data = bytearray()
                            async for chunk in response.aiter_bytes():
                                data.extend(chunk)
                                if len(data) > 1_048_576:
                                    raise ValueError("Service response too large")
                    body = object_body(json.loads(data))
                    result = parse(body)
                except (httpx.HTTPError, TimeoutError, ValueError, TypeError, KeyError, AttributeError) as exc:
                    error = type(exc).__name__
                    retry = not isinstance(exc, httpx.HTTPStatusError) or (
                        exc.response.status_code >= 500 or exc.response.status_code == 429
                    )
                self.trace.record(
                    agent, kind=kind, tool=service, parent=parent,
                    inputs={**inputs, "response_status": response_status, "usage_estimated": model},
                    output=body, error=error, retries=attempt,
                    latency=(perf_counter() - started) * 1000,
                    tokens_in=in_tokens,
                    tokens_out=len(json.dumps(body, ensure_ascii=False).encode()) if model else None,
                    cost=0.0, model=str(body.get("model", "M10")) if model else None,
                )
            if error is None:
                if model:
                    self.emit("spend", agent, {"delta_usd": 0.0, "reserved_tokens": reserved_tokens})
                return result
            if not retry:
                break
        return None
