import asyncio
from collections import Counter
from datetime import UTC, datetime
from html import escape
from pathlib import Path

from pydantic import BaseModel

from .budget import Budget, RunLimits
from .calls import Calls
from .metrics import recent_runs
from .trace import Tracer, TraceStore

import httpx


class SourceFreshness(BaseModel):
    source: str
    records: int
    latest_fetched_at: datetime
    stale_records: int


class Coverage(BaseModel):
    cards: int
    sources: list[SourceFreshness]
    niches: dict[str, int]
    ingestion_runs: dict[str, int]
    active_chunks: int
    new_cards: int
    updated_cards: int


class DriftReport(BaseModel):
    observed_at: datetime
    coverage: Coverage
    verdicts: dict[str, int]
    prior_verdicts: dict[str, int]
    distribution_shift: float | None


def distribution_shift(current: dict[str, int], prior: dict[str, int]) -> float | None:
    current_total, prior_total = sum(current.values()), sum(prior.values())
    if not current_total or not prior_total:
        return None
    return sum(abs(current.get(label, 0) / current_total - prior.get(label, 0) / prior_total)
               for label in current.keys() | prior.keys()) / 2


class DriftMonitor:
    def __init__(
        self, client: httpx.AsyncClient, url: str | None, store: TraceStore,
        limits: RunLimits, versions: dict[str, str],
    ) -> None:
        self.client = client
        self.url = url
        self.store = store
        self.limits = limits
        self.versions = versions
        self.path: Path = store.root / "drift.json"
        self.lock = asyncio.Lock()

    def report(self) -> DriftReport | None:
        if not self.path.exists():
            return None
        return DriftReport.model_validate_json(self.path.read_text())

    async def refresh(self) -> DriftReport | None:
        async with self.lock:
            return await self._refresh()

    async def _refresh(self) -> DriftReport | None:
        if not self.url:
            return self.report()
        trace = Tracer(self.store, "ops-drift", self.versions)
        parent = trace.record("drift", inputs={"step": "poll_ingestion_coverage"})
        calls = Calls(self.client, {"kb": self.url}, Budget(self.limits), trace, lambda *_: None)
        coverage = await calls.request("drift", "kb", "/coverage", Coverage.model_validate,
                                       parent=parent, pages=1)
        previous = self.report()
        if coverage is None:
            return previous
        finished = {key: value for key, value in coverage.ingestion_runs.items() if key != "running"}
        if previous is not None:
            prior_finished = {key: value for key, value in previous.coverage.ingestion_runs.items()
                              if key != "running"}
            if finished == prior_finished:
                return previous

        verdicts: Counter[str] = Counter()
        for run in recent_runs(self.store):
            complete = next((row for row in run if row.output.get("status") == "completed"), None)
            if complete is None or (previous is not None and complete.ts <= previous.observed_at):
                continue
            for row in run:
                entry = row.output.get("case_verdict")
                if isinstance(entry, dict) and row.ts <= complete.ts and isinstance(entry.get("verdict"), str):
                    verdicts[entry["verdict"]] += 1
        prior = previous.verdicts if previous is not None else {}
        report = DriftReport(
            observed_at=datetime.now(UTC), coverage=coverage, verdicts=dict(verdicts),
            prior_verdicts=prior, distribution_shift=distribution_shift(dict(verdicts), prior),
        )
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(report.model_dump_json(indent=2) + "\n")
        temporary.replace(self.path)
        trace.record("drift", parent=parent, output={"report": report.model_dump(mode="json")})
        return report


def dashboard_section(report: DriftReport | None) -> str:
    if report is None:
        return "<p>Waiting for a knowledge-base coverage snapshot.</p>"
    coverage = report.coverage
    shift = ("Needs two windows with verdicts." if report.distribution_shift is None
             else f"{report.distribution_shift:.1%} total variation from the previous window.")
    sources = "".join(
        f"<li>{escape(source.source)} · {source.records} records · {source.stale_records} stale · "
        f"last fetched {escape(source.latest_fetched_at.date().isoformat())}</li>"
        for source in coverage.sources
    )
    niches = ", ".join(f"{escape(name)} ({count})" for name, count in
                       sorted(coverage.niches.items(), key=lambda item: (-item[1], item[0]))[:10])
    current_verdicts = ", ".join(f"{escape(label)} ({count})" for label, count in sorted(report.verdicts.items()))
    prior_verdicts = ", ".join(f"{escape(label)} ({count})" for label, count in sorted(report.prior_verdicts.items()))
    return (f"<p>Updated {escape(report.observed_at.isoformat())}. {coverage.cards} cards across "
            f"{len(coverage.niches)} niches. {shift}</p><ul>{sources}</ul>"
            f"<p>Highest coverage: {niches or 'No niches available.'}</p>"
            f"<p>Current verdicts: {current_verdicts or 'None'}. Previous: {prior_verdicts or 'None'}.</p>")
