import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
import json
import logging
import os
from time import monotonic
from typing import Literal

import httpx

from schemas import DimensionScore, EvidenceItem, StudentProfile, Verdict
from services.analyst.src.trends import Gap, find_gaps
from services.ideation.src.debate import debate
from services.agentops.src.budget import Allowance, Budget, BudgetExceeded, RunLimits
from services.agentops.src.calls import Calls
from services.agentops.src.trace import Tracer, TraceStore
from services.critic.src.check import CheckRequest, Claim, InputRejected, check_claims, clean_input
from services.validators.src.scoring import (
    acquire, sanitize_evidence, score_dimensions, scout_results, source_features,
)
from services.verdict.src.models import AcceptedObjection, VerdictRequest

from .judgment import check_verdict, issue_verdict, request_for
from .models import DiscoverStart, ValidateStart, WhatIf
from .state import Run, TERMINAL

LOG = logging.getLogger(__name__)


@dataclass
class Case:
    request: VerdictRequest
    verdict: Verdict


class Supervisor:
    def __init__(
        self, client: httpx.AsyncClient, urls: dict[str, str], limits: RunLimits,
        traces: TraceStore, versions: dict[str, str], cache_ttl: int = 300,
    ) -> None:
        self.client = client
        self.urls = urls
        self.limits = limits
        self.traces = traces
        self.versions = versions
        self.cache_ttl = cache_ttl
        self.runs: dict[str, Run] = {}
        self.cases: dict[str, Case] = {}
        self.case_lock = asyncio.Lock()
        self.model_slots = asyncio.Semaphore(min(3, max(1, int(os.getenv("SCORER_CONCURRENCY", "2")))))
        self.evidence_cache: dict[str, tuple[float, list[EvidenceItem], float | None]] = {}
        self.score_cache: dict[str, tuple[float, list[DimensionScore]]] = {}

    def calls(self, run: Run) -> Calls:
        return Calls(self.client, self.urls, run.budget, run.trace, run.emit, run.reserve, self.model_slots)

    def start(self, payload: ValidateStart | DiscoverStart, *, now: datetime | None = None) -> Run:
        existing = self.runs.get(payload.run_id)
        if existing is not None:
            return existing
        kind: Literal["validate", "discover"] = "validate" if isinstance(payload, ValidateStart) else "discover"
        tracer = Tracer(self.traces, payload.run_id, self.versions)
        try:
            if isinstance(payload, ValidateStart):
                payload = payload.model_copy(update={
                    "title": clean_input(payload.title, 500),
                    "idea_text": clean_input(payload.idea_text, 20_000),
                })
            else:
                payload = payload.model_copy(update={"query": clean_input(payload.query, 2000)})
            if payload.profile is None or payload.profile.user_id != payload.user_id:
                raise InputRejected("A matching student profile is required.")
            profile = payload.profile.model_copy(update={
                "skills": [clean_input(s, 120) for s in payload.profile.skills[:24]],
                "interests": [clean_input(s, 120) for s in payload.profile.interests[:24]],
            })
            payload = payload.model_copy(update={"profile": profile})
        except InputRejected:
            tracer.record("critic", output={"blocked_input": True}, error="InputRejected")
            raise
        while len(self.runs) >= 128:
            terminal = next((rid for rid, item in self.runs.items() if item.status in TERMINAL), None)
            if terminal is None:
                raise RuntimeError("All run slots are busy")
            self.runs.pop(terminal)
        run = Run(kind, tracer, Budget(self.limits))
        now = now or datetime.now(UTC)
        run.root = tracer.record(
            "supervisor", inputs={"kind": kind, "request": payload.model_dump(mode="json"),
                                  "clock": now.isoformat(), "limits": self.limits.model_dump(),
                                  "services": sorted(self.urls)},
        )
        self.runs[payload.run_id] = run
        run.task = asyncio.create_task(self.execute(run, payload, profile, now))
        return run

    async def execute(
        self, run: Run, payload: ValidateStart | DiscoverStart,
        profile: StudentProfile, now: datetime,
    ) -> None:
        run.emit("agent_started", "supervisor", {"step": run.kind})
        try:
            if isinstance(payload, ValidateStart):
                answer = await run.question()
                result = await self.validate(run, payload, profile, answer, now)
            else:
                result = await self.discover(run, payload, profile, now)
            run.finish("completed", result)
        except BudgetExceeded as exc:
            declined = run.approval is not None and run.approval.done() and not run.approval.cancelled() and not run.approval.result()
            run.finish("declined" if declined else "error", {"reason": str(exc)})
        except TimeoutError:
            run.finish("error", {"reason": "Timed out waiting for input."})
        except Exception:
            LOG.exception("Run failed run_id=%s", run.trace.run_id)
            run.finish("error", {"reason": "Orchestration could not complete."})

    @staticmethod
    def key(*parts: object) -> str:
        return sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    async def validate(
        self, run: Run, payload: ValidateStart, profile: StudentProfile, answer: str,
        now: datetime,
    ) -> dict[str, object]:
        assert run.root is not None
        calls = self.calls(run)
        description = f"{payload.idea_text}\nFirst audience and scope: {answer}"
        cache_key = self.key(payload.title, description, self.versions["prompts"])
        hit = self.evidence_cache.get(cache_key)
        if hit is not None and monotonic() - hit[0] < self.cache_ttl:
            _, evidence, trend = hit
            run.trace.record("retrieval", parent=run.root, cache_hit=True, output={
                "evidence": [item.model_dump(mode="json") for item in evidence], "growth": trend,
                "cache_key": cache_key,
            })
        else:
            run.trace.record("retrieval", parent=run.root, output={"cache_lookup": True})
            pages = 6 * int("scouts" in self.urls) + 3 * int("kb" in self.urls)
            await run.reserve(Allowance(pages=pages, steps=10), preflight=True)
            evidence, trend = await acquire(calls, payload.title, description, run.root, now=now)
            if evidence:
                self.evidence_cache[cache_key] = (monotonic(), evidence, trend)
                if len(self.evidence_cache) > 256:
                    del self.evidence_cache[next(iter(self.evidence_cache))]
        verdict = await self.evaluate(
            run, payload.idea_id, payload.version, payload.title, description, profile,
            payload.profile_version, evidence, trend,
        )
        return verdict.model_dump(mode="json")

    async def evaluate(
        self, run: Run, idea_id: str, version: int, title: str, description: str,
        profile: StudentProfile, profile_version: int, evidence: list[EvidenceItem],
        trend: float | None,
    ) -> Verdict:
        assert run.root is not None
        calls = self.calls(run)
        features = source_features(evidence, profile, trend)
        score_key = self.key(title, description, profile_version, profile.model_dump(mode="json"),
                             self.versions, [(e.evidence_id, e.quote, e.source, e.url) for e in evidence],
                             features)
        hit = self.score_cache.get(score_key)
        if hit is not None and monotonic() - hit[0] < self.cache_ttl:
            scores = hit[1]
            run.trace.record("validators", parent=run.root, cache_hit=True,
                             output={"scores": [s.model_dump(mode="json") for s in scores],
                                     "cache_key": score_key})
        else:
            run.trace.record("validators", parent=run.root, output={"cache_lookup": True})
            scores = await score_dimensions(calls, title, description, profile, evidence, features, run.root)
            if all(score.score is not None for score in scores):
                self.score_cache[score_key] = (monotonic(), scores)
                if len(self.score_cache) > 256:
                    del self.score_cache[next(iter(self.score_cache))]
        request = request_for(idea_id, version, run.trace.run_id, profile, scores, evidence)
        verdict = await issue_verdict(calls, request, evidence, run.root)
        check_verdict(calls, verdict, run.root)
        self.save_case(run.trace, run.root, request, verdict)
        return verdict

    async def discover(
        self, run: Run, payload: DiscoverStart, profile: StudentProfile, now: datetime,
    ) -> dict[str, object]:
        assert run.root is not None
        calls = self.calls(run)
        gaps = await find_gaps(calls, payload.query, profile.interests, now, run.root)
        if not gaps:
            evidence = await calls.request(
                "scout", "scouts", "/scout", scout_results, parent=run.root, pages=6,
                payload={"idea_title": payload.query[:180], "description": " ".join(profile.interests)},
            )
            clean = sanitize_evidence(calls, run.root, evidence or [])
            if clean:
                focus = " ".join(payload.query.split()[:4])
                # Distinct lead sources produce candidate first releases while retaining corroboration.
                gaps = [Gap(focus, (item, *(other for other in clean if other != item))) for item in clean[:5]]
                run.trace.record("analyst", parent=run.root, output={
                    "fallback": True, "source": "scouts", "gap_count": len(gaps),
                })
        proposals = await debate(calls, gaps, profile, now, run.root)
        ideas: list[tuple[Verdict, dict[str, object]]] = []
        exhausted = False
        for proposal in proposals:
            card = proposal.card
            try:
                evidence, _ = await acquire(
                    calls, card.name, card.text, run.root, now=now, niche=proposal.gap.name,
                    seeds=list(proposal.citations), include_trend=False,
                )
                verdict = await self.evaluate(
                    run, card.id, 1, card.name, card.text, profile,
                    payload.profile_version, evidence, proposal.gap.trend_growth,
                )
            except BudgetExceeded:
                if not run.budget.approved:
                    raise
                exhausted = True
                run.trace.record("supervisor", parent=run.root, output={
                    "budget_stop": True, "completed_ideas": len(ideas),
                })
                break
            ideas.append((verdict, {
                **card.model_dump(mode="json"), "title": card.name, "reason": card.problem,
                "gap_evidence_ids": [item.evidence_id for item in proposal.citations],
                "verdict": verdict.model_dump(mode="json"),
            }))
        ranks = {"GO": 3, "PIVOT": 2, "NO-GO": 1, "INSUFFICIENT_EVIDENCE": 0}
        ideas.sort(key=lambda item: (-ranks[item[0].verdict], -(item[0].score or 0), item[0].idea_id))
        result: dict[str, object] = {"ideas": [idea for _, idea in ideas]}
        if exhausted:
            result["reason"] = "The run allowance was reached after evaluating these ideas."
        elif len(ideas) < 3:
            result["reason"] = "Too few distinct ideas had usable evidence."
        return result

    def save_case(self, trace: Tracer, parent: str, request: VerdictRequest, verdict: Verdict) -> None:
        trace.record("verdict", parent=parent, output={
            "case_request": request.model_dump(mode="json"), "case_verdict": verdict.model_dump(mode="json"),
        })
        previous = self.cases.get(request.idea_id)
        if previous is None or verdict.version >= previous.verdict.version:
            self.cases.pop(request.idea_id, None)
            self.cases[request.idea_id] = Case(request, verdict)
            if len(self.cases) > 256:
                del self.cases[next(iter(self.cases))]

    def case(self, idea_id: str, run_id: str | None = None) -> Case:
        case = self.cases.get(idea_id)
        if case is not None and (run_id is None or case.verdict.run_id == run_id):
            return case
        if run_id is not None:
            for record in reversed(self.traces.read(run_id)):
                raw = record.output.get("case_request")
                if isinstance(raw, dict) and raw.get("idea_id") == idea_id:
                    return Case(VerdictRequest.model_validate(raw),
                                Verdict.model_validate(record.output.get("case_verdict")))
        raise LookupError("No verdict exists for this idea")

    def scenario_calls(self, case: Case) -> tuple[Calls, str]:
        trace = Tracer(self.traces, case.verdict.run_id, self.versions)
        calls = Calls(self.client, self.urls, Budget(self.limits), trace, lambda *_: None)
        return calls, trace.record("scenario", inputs={"idea_id": case.request.idea_id})

    async def challenge(
        self, idea_id: str, claim_id: str, version: int | None = None, run_id: str | None = None,
    ) -> dict[str, object]:
        async with self.case_lock:
            case = self.case(idea_id, run_id)
            calls, parent = self.scenario_calls(case)
            cited = next((score for score in case.verdict.scores if claim_id in score.evidence_ids), None)
            info: dict[str, object] = {"idea_id": idea_id, "claim_id": claim_id, "accepted": False}
            if cited is None or cited.score is None or not cited.reason.strip():
                return {**info, "reason": "No scored claim cites this evidence."}
            already = any(claim_id in item.evidence_ids for item in case.request.accepted_objections)
            checked = check_claims(CheckRequest(claims=[
                Claim(id=cited.dimension.value, text=cited.reason, evidence_ids=[claim_id]),
            ], evidence=case.verdict.evidence))[0]
            calls.trace.record("critic", parent=parent,
                               output={"challenge": checked.model_dump(mode="json"), "duplicate": already})
            if checked.supported or already:
                return {**info, "reason": "This objection was already applied." if already else checked.reason}
            next_version = version or case.verdict.version + 1
            if next_version <= case.verdict.version:
                raise LookupError("Stale verdict version")
            request = case.request.model_copy(update={
                "version": next_version,
                "accepted_objections": [*case.request.accepted_objections,
                    AcceptedObjection(dimension=cited.dimension, evidence_ids=[claim_id])],
            })
            result = await issue_verdict(calls, request, case.verdict.evidence, parent, degrade=False)
            self.save_case(calls.trace, parent, request, result)
            updated = next(score for score in result.scores if score.dimension == cited.dimension)
            return {
                **info, "accepted": True, "version": next_version, "verdict": result.model_dump(mode="json"),
                "dimension": cited.dimension.value, "score_before": cited.score,
                "score_after": updated.score, "confidence_before": cited.confidence,
                "confidence_after": updated.confidence, "reason": checked.reason,
            }

    async def whatif(self, idea_id: str, payload: WhatIf, run_id: str | None = None) -> Verdict:
        async with self.case_lock:
            case = self.case(idea_id, run_id)
            if payload.version <= case.verdict.version:
                raise LookupError("Stale verdict version")
            calls, parent = self.scenario_calls(case)
            request = case.request.model_copy(update={"version": payload.version - 1})
            verdict = await issue_verdict(calls, request, case.verdict.evidence, parent, payload, degrade=False)
            scores = [
                score.model_copy(update={"score": payload.new_score})
                if score.dimension == payload.dimension else score for score in request.scores
            ]
            request = request.model_copy(update={"version": payload.version, "scores": scores})
            self.save_case(calls.trace, parent, request, verdict)
            return verdict
