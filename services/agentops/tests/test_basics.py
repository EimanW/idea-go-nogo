from pathlib import Path

import pytest

from services.agentops.src.budget import Allowance, Budget, BudgetExceeded, RunLimits
from services.agentops.src.trace import Tracer, TraceStore


def test_trace_round_trip(tmp_path: Path) -> None:
    store = TraceStore(tmp_path)
    trace = Tracer(store, "run-1", {"prompts": "v1"})
    parent = trace.record("supervisor")
    trace.record("scout", kind="tool_call", tool="scouts", parent=parent)
    root, tool = store.read("run-1")
    assert root.step_id == tool.parent_step
    assert root.input["versions"] == {"prompts": "v1"}
    with pytest.raises(ValueError):
        store.read("../unsafe")


def test_budget_reservation_is_atomic_and_extension_is_bounded() -> None:
    budget = Budget(RunLimits.load(Path("config/orchestration.json")))
    budget.reserve(Allowance(pages=5, steps=1))
    with pytest.raises(BudgetExceeded):
        budget.reserve(Allowance(pages=1, steps=3))
    assert budget.used.steps == 1
    budget.authorize_extension()
    budget.reserve(Allowance(pages=budget.limits.extension.pages))
    with pytest.raises(BudgetExceeded):
        budget.reserve(Allowance(pages=1))
