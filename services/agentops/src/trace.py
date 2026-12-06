from datetime import UTC, datetime
from pathlib import Path
import re
from threading import Lock
from typing import Literal
from uuid import uuid4

from schemas import TraceRecord


class TraceStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.lock = Lock()

    def path(self, run_id: str) -> Path:
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", run_id):
            raise ValueError("Invalid run ID")
        return self.root / f"{run_id}.jsonl"

    def append(self, record: TraceRecord) -> None:
        with self.lock:
            self.root.mkdir(parents=True, exist_ok=True)
            with self.path(record.run_id).open("a", encoding="utf-8") as handle:
                handle.write(record.model_dump_json() + "\n")

    def read(self, run_id: str) -> list[TraceRecord]:
        path = self.path(run_id)
        with self.lock:
            if not path.exists():
                return []
            return [TraceRecord.model_validate_json(line) for line in path.read_text().splitlines()]


class Tracer:
    def __init__(self, store: TraceStore, run_id: str, versions: dict[str, str]) -> None:
        self.store = store
        self.run_id = run_id
        self.versions = versions

    def record(
        self,
        agent: str,
        *,
        kind: Literal["tool_call", "llm_call", "decision"] = "decision",
        tool: str | None = None,
        inputs: dict[str, object] | None = None,
        output: dict[str, object] | None = None,
        parent: str | None = None,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        cost: float | None = None,
        latency: float | None = None,
        retries: int = 0,
        model: str | None = None,
        cache_hit: bool = False,
        error: str | None = None,
    ) -> str:
        step = uuid4().hex
        self.store.append(TraceRecord(
            run_id=self.run_id, step_id=step, parent_step=parent, kind=kind,
            agent=agent, tool=tool, input={**(inputs or {}), "versions": self.versions},
            output=output or {}, tokens_in=tokens_in, tokens_out=tokens_out,
            cost_usd=cost, latency_ms=latency, retries=retries, model=model,
            cache_hit=cache_hit, error=error, ts=datetime.now(UTC),
        ))
        return step
