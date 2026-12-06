import asyncio
from pathlib import Path

import httpx

from services.agentops.src.budget import RunLimits
from services.agentops.src.drift import DriftMonitor, dashboard_section, distribution_shift
from services.agentops.src.metrics import AgentMetrics, recent_runs
from services.agentops.src.trace import Tracer, TraceStore


def test_metrics_and_drift_deduplicate_ingestion_poll(tmp_path: Path) -> None:
    assert distribution_shift({"GO": 2}, {"GO": 1, "PIVOT": 1}) == 0.5
    assert distribution_shift({}, {"GO": 2}) is None
    store = TraceStore(tmp_path)
    trace = Tracer(store, "test", {})
    trace.record("scout", kind="tool_call", tool="scouts", latency=123)
    trace.record("validator", output={"cache_lookup": True})
    trace.record("critic", output={"blocked_injection": True})
    trace.record("validator", cache_hit=True, output={"fallback": True})
    trace.record("supervisor", output={"status": "completed"})

    async def check() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(
            200, json={"cards": 3, "sources": [], "niches": {"<script>": 2}, "ingestion_runs": {"passed": 1},
                       "active_chunks": 4, "new_cards": 3, "updated_cards": 0},
        ))) as client:
            monitor = DriftMonitor(client, "http://kb", store,
                                   RunLimits.load(Path("config/orchestration.json")), {})
            first = await monitor.refresh()
            assert first is not None
            assert first == await monitor.refresh()
            assert "&lt;script&gt;" in dashboard_section(first)

    asyncio.run(check())
    metrics = AgentMetrics(recent_runs(store))
    assert metrics.cache_hit_rate == 0.5
    assert metrics.blocked == 1
    assert 'idea_orchestration_latency_seconds{agent="scout"} 0.123' in metrics.prometheus()
    assert "Ingestion drift" in metrics.dashboard("")
