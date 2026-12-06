from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
import re
from threading import Condition
from typing import Protocol
from urllib.parse import urlencode

import httpx

from schemas import (
    Dimension,
    DimensionScore,
    EvidenceItem,
    Sensitivity,
    StudentProfile,
    Verdict,
    VerdictFlip,
    VerdictGate,
)

from .api_models import StreamEvent


class DownstreamClient(Protocol):
    def start_discover(
        self, run_id: str, user_id: str, query: str
    ) -> dict[str, object]: ...

    def start_validate(
        self, run_id: str, user_id: str, idea_id: str, idea_text: str
    ) -> dict[str, object]: ...

    def get_run(self, run_id: str) -> dict[str, object] | None: ...

    def stream_events(self, run_id: str) -> Iterator[StreamEvent]: ...

    def answer(
        self, run_id: str, question_id: str, answer: str
    ) -> dict[str, object]: ...

    def approve(self, run_id: str, approve: bool) -> dict[str, object]: ...

    def challenge(self, idea_id: str, claim_id: str) -> dict[str, object]: ...

    def whatif(
        self,
        idea_id: str,
        version: int,
        dimension: Dimension,
        new_score: float,
    ) -> Verdict: ...


def canned_verdict(idea_id: str = "idea-canned", version: int = 1) -> Verdict:
    dimension_scores = [
        DimensionScore(
            dimension=Dimension.DEMAND_PAIN,
            score=3.5,
            confidence=0.9,
            evidence_ids=["card_0001#c1"],
            reason="card_0001#c1 supports the demand-pain estimate.",
            rubric_version="r1",
            model="scorer-v1",
        ),
        DimensionScore(
            dimension=Dimension.COMPETITION,
            score=2.0,
            confidence=0.9,
            evidence_ids=["card_0001#c2"],
            reason="card_0001#c2 documents existing alternatives.",
            rubric_version="r1",
            model="scorer-v1",
        ),
        DimensionScore(
            dimension=Dimension.DIFFERENTIATION,
            score=3.0,
            confidence=0.9,
            evidence_ids=["card_0001#c3"],
            reason="card_0001#c3 supports a focused student niche.",
            rubric_version="r1",
            model="scorer-v1",
        ),
        DimensionScore(
            dimension=Dimension.FEASIBILITY,
            score=4.0,
            confidence=0.9,
            evidence_ids=["card_0001#c4"],
            reason="card_0001#c4 supports a manageable first release.",
            rubric_version="r1",
            model="scorer-v1",
        ),
        DimensionScore(
            dimension=Dimension.RISK,
            score=3.5,
            confidence=0.9,
            evidence_ids=["card_0001#c5"],
            reason="card_0001#c5 identifies a privacy risk.",
            rubric_version="r1",
            model="scorer-v1",
        ),
        DimensionScore(
            dimension=Dimension.LEARNING,
            score=4.5,
            confidence=0.9,
            evidence_ids=["card_0001#c6"],
            reason="card_0001#c6 supports a useful learning opportunity.",
            rubric_version="r1",
            model="scorer-v1",
        ),
    ]
    evidence = [
        EvidenceItem(
            evidence_id="card_0001#c1",
            card_id="card_0001",
            quote="Students describe spending hours finding study groups that fit their schedules.",
            source="Hacker News",
            url="https://news.ycombinator.com/item?id=41234567",
            retrieved_at=datetime(2026, 1, 15, tzinfo=UTC),
        ),
        EvidenceItem(
            evidence_id="card_0001#c2",
            card_id="card_0001",
            quote="Open-source planners already offer task lists, calendars, and study timers.",
            source="GitHub",
            url="https://github.com/topics/study-planner",
            retrieved_at=datetime(2026, 1, 16, tzinfo=UTC),
        ),
        EvidenceItem(
            evidence_id="card_0001#c3",
            card_id="card_0001",
            quote="Learners value small study groups organized around a shared course.",
            source="Product Hunt",
            url="https://www.producthunt.com/products/study-groups",
            retrieved_at=datetime(2026, 1, 17, tzinfo=UTC),
        ),
        EvidenceItem(
            evidence_id="card_0001#c4",
            card_id="card_0001",
            quote="A first release can use course schedules and lightweight group matching.",
            source="GitHub",
            url="https://github.com/topics/education",
            retrieved_at=datetime(2026, 1, 18, tzinfo=UTC),
        ),
        EvidenceItem(
            evidence_id="card_0001#c5",
            card_id="card_0001",
            quote="Students raise privacy concerns when sharing schedules and course details.",
            source="Hacker News",
            url="https://news.ycombinator.com/item?id=41234568",
            retrieved_at=datetime(2026, 1, 19, tzinfo=UTC),
        ),
        EvidenceItem(
            evidence_id="card_0001#c6",
            card_id="card_0001",
            quote="Learners are willing to try new tools when they improve peer accountability.",
            source="Product Hunt",
            url="https://www.producthunt.com/topics/education",
            retrieved_at=datetime(2026, 1, 20, tzinfo=UTC),
        ),
    ]
    return Verdict(
        idea_id=idea_id,
        version=version,
        run_id="run-canned",
        verdict="GO",
        stability="BORDERLINE",
        score=70.5,
        confidence=0.9,
        gates=VerdictGate(
            evidence="pass", feasibility="pass", risk="pass", duplicate="pass"
        ),
        gate_reasons={},
        weights={
            Dimension.DEMAND_PAIN: 15,
            Dimension.COMPETITION: 15,
            Dimension.DIFFERENTIATION: 15,
            Dimension.FEASIBILITY: 25,
            Dimension.RISK: 10,
            Dimension.LEARNING: 20,
        },
        thresholds={"T_go": 70, "T_no": 50, "floor": 1.5},
        scores=dimension_scores,
        evidence=evidence,
        weakest_dimension=None,
        what_would_make_go=[],
        sensitivity=Sensitivity(
            runs=14,
            flipped=True,
            flips=[
                VerdictFlip(
                    change="feasibility weight -20%",
                    score=69.87,
                    verdict="PIVOT",
                )
            ],
        ),
        versions={
            "engine": "m11@v1",
            "rubrics": "r1",
            "profile_weights": "w1",
        },
    )


def _calculate_fake_verdict(
    scores: list[DimensionScore],
    idea_id: str,
    version: int,
    run_id: str,
    evidence: list[EvidenceItem],
    accepted_objections: list[dict[str, object]] | None = None,
) -> Verdict:
    from services.verdict.src.config import load_config
    from services.verdict.src.engine import calculate_verdict
    from services.verdict.src.models import (
        AcceptedObjection,
        EvidenceSummary,
        VerdictRequest,
    )

    profile = StudentProfile(
        user_id="fake-user",
        skills=["python", "research"],
        hours_per_week=10,
        weeks_available=12,
        team_size=2,
        compute="laptop",
        goal="portfolio",
        interests=["education"],
    )
    source_count = len({item.source for item in evidence})
    request = VerdictRequest(
        idea_id=idea_id,
        version=version,
        run_id=run_id,
        profile=profile,
        scores=scores,
        evidence_summary=EvidenceSummary(
            n_sources=max(5, source_count),
            n_platforms=max(3, source_count),
        ),
        effort_hours_estimate=100,
        risk_blockers=[],
        duplicate_product=None,
        accepted_objections=[
            AcceptedObjection.model_validate(objection)
            for objection in accepted_objections or []
        ],
    )
    verdict = calculate_verdict(request, load_config())
    return verdict.model_copy(update={"evidence": evidence})


def _pivot_verdict(idea_id: str, version: int, run_id: str) -> Verdict:
    baseline = canned_verdict(idea_id, version)
    scores = [
        score.model_copy(update={"score": 3.0})
        if score.dimension == Dimension.DEMAND_PAIN
        else score
        for score in baseline.scores
    ]
    return _calculate_fake_verdict(
        scores, idea_id, version, run_id, baseline.evidence
    )


def _stable_verdict(idea_id: str, version: int, run_id: str) -> Verdict:
    baseline = canned_verdict(idea_id, version)
    scores = [score.model_copy(update={"score": 4.0}) for score in baseline.scores]
    return _calculate_fake_verdict(
        scores, idea_id, version, run_id, baseline.evidence
    )


def _feasibility_no_go(idea_id: str, version: int, run_id: str) -> Verdict:
    baseline = canned_verdict(idea_id, version)
    return baseline.model_copy(
        update={
            "run_id": run_id,
            "verdict": "NO-GO",
            "stability": "STABLE",
            "score": None,
            "confidence": None,
            "gates": VerdictGate(
                evidence="pass", feasibility="fail", risk="pass", duplicate="pass"
            ),
            "gate_reasons": {"feasibility": "Needs 400h, you have 240h."},
            "scores": [],
            "evidence": [],
            "weakest_dimension": None,
            "what_would_make_go": [],
            "sensitivity": Sensitivity(runs=0, flipped=False, flips=[]),
        }
    )


class FakeOrchestratorClient:
    def __init__(self, run_budget_usd: float = 0.25) -> None:
        self._runs: dict[str, dict[str, object]] = {}
        self.forwarded: list[tuple[str, dict[str, object]]] = []
        self._run_budget_usd = run_budget_usd
        self._approval_condition = Condition()
        self._approval_decisions: dict[str, bool] = {}
        self._answer_submissions: dict[str, str] = {}
        self._idea_verdicts: dict[str, Verdict] = {}
        self._challenge_base_scores: dict[str, list[DimensionScore]] = {}
        self._accepted_objections: dict[str, list[dict[str, object]]] = {}

    def _start(
        self, run_id: str, payload: dict[str, object], result: dict[str, object]
    ) -> dict[str, object]:
        run: dict[str, object] = {
            "run_id": run_id,
            "kind": payload.get("kind", "validate"),
            "status": "running",
            "result": result,
        }
        with self._approval_condition:
            self._runs[run_id] = run
            self._approval_decisions.pop(run_id, None)
            self._answer_submissions.pop(run_id, None)
        self.forwarded.append((run_id, payload))
        return run

    def start_discover(
        self, run_id: str, user_id: str, query: str
    ) -> dict[str, object]:
        ideas: list[dict[str, object]] = [
            {
                "id": "fake-stable-go",
                "title": "Campus Study Pods",
                "reason": "Students can find small, course-specific study groups.",
                "text": "A lightweight way to find course-specific study groups.",
                "verdict": _stable_verdict("fake-stable-go", 1, run_id).model_dump(
                    mode="json"
                ),
            },
            {
                "id": "fake-borderline-go",
                "title": "Study Planner for Busy Students",
                "reason": "A focused planner addresses a recurring scheduling pain.",
                "text": "A student learning planner with shared study schedules.",
                "verdict": canned_verdict(
                    "fake-borderline-go", 1
                ).model_copy(update={"run_id": run_id}).model_dump(mode="json"),
            },
            {
                "id": "fake-pivot",
                "title": "Peer Accountability Circles",
                "reason": "A small score lift could make peer accountability viable.",
                "text": "A peer-accountability idea that may need a pivot.",
                "verdict": _pivot_verdict("fake-pivot", 1, run_id).model_dump(
                    mode="json"
                ),
            },
            {
                "id": "fake-no-go",
                "title": "All-in-One Campus Platform",
                "reason": "The proposed first release exceeds the available build time.",
                "text": "A huge campus platform requiring 400 hours to build.",
                "verdict": _feasibility_no_go("fake-no-go", 1, run_id).model_dump(
                    mode="json"
                ),
            },
        ]
        return self._start(
            run_id,
            {"kind": "discover", "user_id": user_id, "query": query},
            {"ideas": ideas},
        )

    def start_validate(
        self,
        run_id: str,
        user_id: str,
        idea_id: str,
        idea_text: str,
        *,
        title: str = "",
    ) -> dict[str, object]:
        normalized_text = f"{title} {idea_text}".casefold()
        if re.search(r"\b(?:huge|platform)\b", normalized_text):
            verdict = _feasibility_no_go(idea_id, 1, run_id)
        elif re.search(r"\b(?:thin|niche)\b", normalized_text):
            verdict = canned_verdict(idea_id, 1).model_copy(
                update={
                    "run_id": run_id,
                    "verdict": "INSUFFICIENT_EVIDENCE",
                    "stability": "STABLE",
                    "score": None,
                    "confidence": None,
                    "gates": VerdictGate(
                        evidence="fail",
                        feasibility="pass",
                        risk="pass",
                        duplicate="pass",
                    ),
                    "gate_reasons": {
                        "evidence": "2 sources on 1 platform, need 3 on 2."
                    },
                    "scores": [],
                    "evidence": [],
                    "weakest_dimension": None,
                    "what_would_make_go": [],
                    "sensitivity": Sensitivity(runs=0, flipped=False, flips=[]),
                }
            )
        elif re.search(r"\bpivot\b", normalized_text):
            verdict = _pivot_verdict(idea_id, 1, run_id)
        else:
            verdict = canned_verdict(idea_id, 1).model_copy(
                update={"run_id": run_id}
            )
        self.register_idea_verdict(idea_id, verdict)
        return self._start(
            run_id,
            {
                "kind": "validate",
                "user_id": user_id,
                "idea_id": idea_id,
                "idea_text": idea_text,
            },
            verdict.model_dump(mode="json"),
        )

    def get_run(self, run_id: str) -> dict[str, object] | None:
        with self._approval_condition:
            run = self._runs.get(run_id)
            return dict(run) if run is not None else None

    def register_idea_verdict(self, idea_id: str, verdict: Verdict) -> None:
        self._idea_verdicts[idea_id] = verdict
        self._challenge_base_scores[idea_id] = [
            score.model_copy(deep=True) for score in verdict.scores
        ]
        self._accepted_objections[idea_id] = []

    def has_idea_verdict(self, idea_id: str) -> bool:
        return idea_id in self._idea_verdicts

    def set_run_result(
        self, run_id: str, status: str, result: dict[str, object] | None
    ) -> None:
        with self._approval_condition:
            run = self._runs.get(run_id)
            if run is not None:
                run["status"] = status
                run["result"] = result

    def stream_events(self, run_id: str) -> Iterator[StreamEvent]:
        now = datetime.now(UTC)
        estimated_cost = max(
            self._run_budget_usd + 0.25, self._run_budget_usd * 1.5
        )
        with self._approval_condition:
            run = self._runs.get(run_id)
            if run is None:
                raise ValueError("Run not found")
            run_kind = run.get("kind")
        initial_events: list[tuple[str, str, dict[str, object], float]] = [
            ("agent_started", "orchestrator", {"step": "analysis"}, 0.0),
            ("tool_call", "scout", {"tool": "search", "query": "student ideas"}, 0.0),
            ("tool_call", "scout", {"tool": "fetch", "items": 3}, 0.0),
        ]
        follow_up_events: list[tuple[str, str, dict[str, object], float]] = [
            ("spend", "orchestrator", {"delta_usd": 0.01}, 0.01),
            ("spend", "orchestrator", {"delta_usd": 0.02}, 0.03),
        ]
        event_count = 0
        for event_type, agent, detail, cost in initial_events:
            yield StreamEvent(
                type=event_type,  # type: ignore[arg-type]
                agent=agent,
                detail=detail,
                cost_usd_total=cost,
                ts=now + timedelta(milliseconds=event_count),
            )
            event_count += 1

        if run_kind == "validate":
            question_id = "q1"
            with self._approval_condition:
                run = self._runs[run_id]
                run["status"] = "awaiting_answer"
                run["question_id"] = question_id
            yield StreamEvent(
                type="question",
                agent="clarifier",
                detail={
                    "question_id": question_id,
                    "question": "Which students should this idea serve first?",
                },
                cost_usd_total=0.0,
                ts=now + timedelta(milliseconds=event_count),
            )
            event_count += 1
            with self._approval_condition:
                answer_received = self._approval_condition.wait_for(
                    lambda: run_id in self._answer_submissions, timeout=900
                )
                if not answer_received:
                    self._runs[run_id]["status"] = "error"
                else:
                    self._runs[run_id]["status"] = "running"
            if not answer_received:
                yield StreamEvent(
                    type="error",
                    agent="clarifier",
                    detail={"reason": "Timed out waiting for an answer."},
                    cost_usd_total=0.0,
                    ts=now + timedelta(milliseconds=event_count),
                )
                return

        for event_type, agent, detail, cost in follow_up_events:
            yield StreamEvent(
                type=event_type,  # type: ignore[arg-type]
                agent=agent,
                detail=detail,
                cost_usd_total=cost,
                ts=now + timedelta(milliseconds=event_count),
            )
            event_count += 1

        with self._approval_condition:
            self._runs[run_id]["status"] = "awaiting_approval"
        yield StreamEvent(
            type="approval_needed",
            agent="orchestrator",
            detail={"estimated_cost": estimated_cost, "budget": self._run_budget_usd},
            cost_usd_total=0.03,
            ts=now + timedelta(milliseconds=event_count),
        )
        event_count += 1
        with self._approval_condition:
            approval_received = self._approval_condition.wait_for(
                lambda: run_id in self._approval_decisions, timeout=900
            )
            if not approval_received:
                self._runs[run_id]["status"] = "error"
                final_status = "error"
                result = self._runs[run_id]["result"]
            else:
                approved = self._approval_decisions[run_id]
                run = self._runs[run_id]
                final_status = "completed" if approved else "declined"
                run["status"] = final_status
                result = run["result"]
        if not approval_received:
            yield StreamEvent(
                type="error",
                agent="orchestrator",
                detail={"reason": "Timed out waiting for approval."},
                cost_usd_total=0.03,
                ts=now + timedelta(milliseconds=event_count),
            )
            return
        yield StreamEvent(
            type="done",
            agent="verdict",
            detail={"status": final_status, "result": result},
            cost_usd_total=0.03,
            ts=now + timedelta(milliseconds=event_count),
        )

    def answer(
        self, run_id: str, question_id: str, answer: str
    ) -> dict[str, object]:
        with self._approval_condition:
            run = self._runs.get(run_id)
            if run is None:
                raise ValueError("Run not found")
            if (
                run.get("status") != "awaiting_answer"
                or run.get("question_id") != question_id
            ):
                raise ValueError("The run is not waiting for this question")
            self._answer_submissions[run_id] = answer
            run["status"] = "running"
            self._approval_condition.notify_all()
        return {
            "run_id": run_id,
            "question_id": question_id,
            "accepted": bool(answer),
        }

    def approve(self, run_id: str, approve: bool) -> dict[str, object]:
        with self._approval_condition:
            run = self._runs.get(run_id)
            if run is None:
                raise ValueError("Run not found")
            status = "running" if approve else "declined"
            run["status"] = status
            self._approval_decisions[run_id] = approve
            self._approval_condition.notify_all()
        return {"run_id": run_id, "accepted": approve, "status": status}

    def challenge(self, idea_id: str, claim_id: str) -> dict[str, object]:
        verdict = self._idea_verdicts.get(idea_id)
        cited_score = (
            next(
                (
                    score
                    for score in verdict.scores
                    if claim_id in score.evidence_ids
                ),
                None,
            )
            if verdict is not None
            else None
        )
        accepted = (
            cited_score is not None
            and cited_score.score is not None
            and not claim_id.endswith(("#c2", "#c4", "#c6"))
        )
        if accepted and cited_score is not None and cited_score.score is not None:
            assert verdict is not None
            base_scores = self._challenge_base_scores.get(
                idea_id, verdict.scores
            )
            accepted_objections = self._accepted_objections.setdefault(idea_id, [])
            accepted_objections.append(
                {
                    "dimension": cited_score.dimension.value,
                    "evidence_ids": [claim_id],
                }
            )
            updated_version = verdict.version + 1
            updated_verdict = _calculate_fake_verdict(
                base_scores,
                idea_id,
                updated_version,
                verdict.run_id,
                verdict.evidence,
                accepted_objections,
            )
            updated_score = next(
                item for item in updated_verdict.scores
                if item.dimension == cited_score.dimension
            )
            self._idea_verdicts[idea_id] = updated_verdict
            return {
                "idea_id": idea_id,
                "claim_id": claim_id,
                "accepted": True,
                "version": updated_version,
                "verdict": updated_verdict.model_dump(mode="json"),
                "dimension": cited_score.dimension.value,
                "score_before": cited_score.score,
                "score_after": updated_score.score,
                "confidence_before": cited_score.confidence,
                "confidence_after": updated_score.confidence,
                "reason": (
                    f"The evidence does not sufficiently support the "
                    f"{cited_score.dimension.value} claim."
                ),
            }
        reason = (
            f"The cited evidence supports the claim for {cited_score.dimension.value}."
            if cited_score is not None
            else f"No matching score or evidence was found for {claim_id}."
        )
        return {
            "idea_id": idea_id,
            "claim_id": claim_id,
            "accepted": False,
            "reason": reason,
        }

    def whatif(
        self,
        idea_id: str,
        version: int,
        dimension: Dimension,
        new_score: float,
    ) -> Verdict:
        return self.whatif_from_verdict(
            idea_id, version, dimension, new_score, canned_verdict(idea_id, version)
        )

    def whatif_from_verdict(
        self,
        idea_id: str,
        version: int,
        dimension: Dimension,
        new_score: float,
        baseline: Verdict,
    ) -> Verdict:
        if baseline.score is None or not baseline.scores:
            raise ValueError("A scored baseline verdict is required for what-if")
        if not any(score.dimension == dimension for score in baseline.scores):
            raise ValueError(f"Baseline verdict has no {dimension.value} score")
        scores = [
            score.model_copy(update={"score": new_score})
            if score.dimension == dimension
            else score
            for score in baseline.scores
        ]
        return _calculate_fake_verdict(
            scores, idea_id, version, baseline.run_id, baseline.evidence
        )


class RealOrchestratorClient:
    def __init__(self, base_url: str, timeout_seconds: float = 10.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = httpx.Timeout(timeout_seconds)
        self._client = httpx.Client(timeout=self._timeout)

    def _request(
        self, method: str, path: str, payload: dict[str, object] | None = None
    ) -> dict[str, object]:
        last_error: Exception | None = None
        attempts = 2 if method == "GET" or path in {"/runs/validate", "/runs/discover"} else 1
        for attempt in range(attempts):
            try:
                response = self._client.request(
                    method, f"{self._base_url}{path}", json=payload
                )
                response.raise_for_status()
                body = response.json()
                if not isinstance(body, dict):
                    raise ValueError("Orchestrator response must be a JSON object")
                return body
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_error = exc
                if attempt == attempts - 1 or (
                    isinstance(exc, httpx.HTTPStatusError)
                    and exc.response.status_code < 500
                ):
                    raise
        raise RuntimeError("Orchestrator request failed") from last_error

    def check_input(self, run_id: str, title: str, idea_text: str) -> tuple[str, str]:
        data = self._request("POST", "/input", {"run_id": run_id, "title": title, "idea_text": idea_text})
        clean_title, clean_text = data.get("title"), data.get("idea_text")
        if not isinstance(clean_title, str) or not isinstance(clean_text, str):
            raise ValueError("Orchestrator returned invalid input data")
        return clean_title, clean_text

    def start_discover(
        self, run_id: str, user_id: str, query: str, *,
        profile: StudentProfile | None = None, profile_version: int = 1,
    ) -> dict[str, object]:
        return self._request(
            "POST",
            "/runs/discover",
            {"run_id": run_id, "user_id": user_id, "query": query,
             "profile": profile.model_dump(mode="json") if profile else None,
             "profile_version": profile_version},
        )

    def start_validate(
        self, run_id: str, user_id: str, idea_id: str, idea_text: str, *,
        title: str = "My idea", version: int = 1,
        profile: StudentProfile | None = None, profile_version: int = 1,
    ) -> dict[str, object]:
        return self._request(
            "POST",
            "/runs/validate",
            {
                "run_id": run_id,
                "user_id": user_id,
                "idea_id": idea_id,
                "idea_text": idea_text,
                "title": title, "version": version, "profile_version": profile_version,
                "profile": profile.model_dump(mode="json") if profile else None,
            },
        )

    def get_run(self, run_id: str) -> dict[str, object] | None:
        try:
            return self._request("GET", f"/runs/{run_id}")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return None
            raise

    def stream_events(self, run_id: str) -> Iterator[StreamEvent]:
        for event in self.stream_frames(run_id):
            if event is not None:
                yield event

    def stream_frames(self, run_id: str) -> Iterator[StreamEvent | None]:
        for attempt in range(2):
            yielded = False
            try:
                with self._client.stream(
                    "GET", f"{self._base_url}/runs/{run_id}/events"
                ) as response:
                    response.raise_for_status()
                    data_lines: list[str] = []
                    for line in response.iter_lines():
                        if line.startswith(":"):
                            yield None
                        elif line.startswith("data:"):
                            data_lines.append(line[5:].strip())
                        elif not line and data_lines:
                            yielded = True
                            yield StreamEvent.model_validate_json("\n".join(data_lines))
                            data_lines.clear()
                return
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                if (
                    attempt == 1
                    or yielded
                    or (
                        isinstance(exc, httpx.HTTPStatusError)
                        and exc.response.status_code < 500
                    )
                ):
                    raise

    def answer(
        self, run_id: str, question_id: str, answer: str
    ) -> dict[str, object]:
        return self._request(
            "POST", f"/runs/{run_id}/answer", {"question_id": question_id, "answer": answer}
        )

    def approve(self, run_id: str, approve: bool) -> dict[str, object]:
        return self._request("POST", f"/runs/{run_id}/approve", {"approve": approve})

    def challenge(
        self, idea_id: str, claim_id: str, *, version: int | None = None,
        run_id: str | None = None,
    ) -> dict[str, object]:
        query = "?" + urlencode({"run_id": run_id}) if run_id else ""
        return self._request(
            "POST", f"/ideas/{idea_id}/challenge{query}",
            {"claim_id": claim_id, "version": version},
        )

    def whatif(
        self,
        idea_id: str,
        version: int,
        dimension: Dimension,
        new_score: float,
        *, run_id: str | None = None,
    ) -> Verdict:
        query = "?" + urlencode({"run_id": run_id}) if run_id else ""
        body = self._request(
            "POST",
            f"/ideas/{idea_id}/whatif{query}",
            {
                "version": version,
                "dimension": dimension.value,
                "new_score": new_score,
            },
        )
        return Verdict.model_validate(body)

    def close(self) -> None:
        self._client.close()


HttpOrchestratorClient = RealOrchestratorClient
