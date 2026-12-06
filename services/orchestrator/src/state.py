import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
import json
from typing import Literal

from services.agentops.src.budget import Allowance, Budget, BudgetExceeded
from services.agentops.src.trace import Tracer
from services.critic.src.check import clean_input

Status = Literal["running", "awaiting_answer", "awaiting_approval", "completed", "declined", "error"]
TERMINAL = frozenset({"completed", "declined", "error"})


class Run:
    def __init__(self, kind: Literal["validate", "discover"], trace: Tracer, budget: Budget) -> None:
        self.kind = kind
        self.trace = trace
        self.budget = budget
        self.status: Status = "running"
        self.result: dict[str, object] | None = None
        self.events: list[dict[str, object]] = []
        self.changed = asyncio.Event()
        self.answer: asyncio.Future[str] | None = None
        self.approval: asyncio.Future[bool] | None = None
        self.task: asyncio.Task[None] | None = None
        self.root: str | None = None

    def snapshot(self) -> dict[str, object]:
        return {
            "run_id": self.trace.run_id, "kind": self.kind, "status": self.status,
            "result": self.result, "cost_usd": self.budget.used.cost_usd,
        }

    def emit(self, event: str, agent: str, detail: dict[str, object]) -> None:
        self.events.append({
            "type": event, "agent": agent, "detail": detail,
            "cost_usd_total": self.budget.used.cost_usd, "ts": datetime.now(UTC).isoformat(),
        })
        self.changed.set()

    def transition(self, status: Status, detail: dict[str, object] | None = None) -> None:
        previous = self.status
        self.status = status
        self.trace.record("supervisor", parent=self.root, inputs={"previous": previous},
                          output={"status": status, **(detail or {})})
        self.changed.set()

    async def question(self) -> str:
        self.answer = asyncio.get_running_loop().create_future()
        self.transition("awaiting_answer")
        self.emit("question", "clarifier", {
            "question_id": "audience",
            "question": "Who should this idea serve first, and what should the first release do?",
        })
        answer = await asyncio.wait_for(self.answer, timeout=900)
        self.transition("running", {"answer": answer})
        return answer

    def submit_answer(self, question_id: str, answer: str) -> None:
        if self.status != "awaiting_answer" or question_id != "audience":
            raise LookupError("The run is not waiting for this question")
        if self.answer is None or self.answer.done():
            raise LookupError("This question has already been answered")
        self.answer.set_result(clean_input(answer, 5000))

    async def reserve(self, amount: Allowance, *, preflight: bool = False) -> None:
        try:
            if preflight:
                if not self.budget.limits.base.permits(amount) and not self.budget.approved:
                    raise BudgetExceeded("Planned work exceeds the initial allowance")
            else:
                self.budget.reserve(amount)
            return
        except BudgetExceeded:
            if self.budget.approved:
                raise
        if self.approval is None:
            self.approval = asyncio.get_running_loop().create_future()
            self.transition("awaiting_approval", {"requested": amount.model_dump()})
            self.emit("approval_needed", "supervisor", {
                "budget": self.budget.limits.base.cost_usd,
                "estimated_cost": self.budget.used.cost_usd + amount.cost_usd,
                "reason": "The next work exceeds the initial run allowance.",
                "requested": amount.model_dump(),
                "extension": self.budget.limits.extension.model_dump(),
            })
        approved = await asyncio.wait_for(asyncio.shield(self.approval), timeout=900)
        if not approved:
            raise BudgetExceeded("Budget extension declined")
        if not self.budget.approved:
            self.budget.authorize_extension()
            self.transition("running", {"approved": True})
        if not preflight:
            self.budget.reserve(amount)

    def submit_approval(self, approved: bool) -> None:
        if self.status != "awaiting_approval" or self.approval is None or self.approval.done():
            raise LookupError("The run is not waiting for approval")
        self.approval.set_result(approved)
        self.trace.record("supervisor", parent=self.root, output={"approval": approved})

    def finish(self, status: Literal["completed", "declined", "error"], result: dict[str, object]) -> None:
        self.result = result
        self.transition(status, {"result": result, "usage": self.budget.used.model_dump(),
                                 "approved": self.budget.approved})
        event = "error" if status == "error" else "done"
        detail = dict(result) if event == "error" else {"status": status, "result": result}
        self.emit(event, "supervisor", detail)

    async def stream(self) -> AsyncIterator[str]:
        index = 0
        while True:
            while index < len(self.events):
                yield f"data: {json.dumps(self.events[index])}\n\n"
                index += 1
            if self.status in TERMINAL and index == len(self.events):
                return
            self.changed.clear()
            try:
                await asyncio.wait_for(self.changed.wait(), timeout=4)
            except TimeoutError:
                yield ": keep-alive\n\n"
