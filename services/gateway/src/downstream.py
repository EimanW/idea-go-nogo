from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Protocol

import httpx

from schemas import (
    Dimension,
    DimensionScore,
    EvidenceItem,
    Sensitivity,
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
            rubric_version="r1",
            model="scorer-v1",
        ),
        DimensionScore(
            dimension=Dimension.COMPETITION,
            score=2.0,
            confidence=0.9,
            evidence_ids=["card_0001#c2"],
            rubric_version="r1",
            model="scorer-v1",
        ),
        DimensionScore(
            dimension=Dimension.DIFFERENTIATION,
            score=3.0,
            confidence=0.9,
            evidence_ids=["card_0001#c3"],
            rubric_version="r1",
            model="scorer-v1",
        ),
        DimensionScore(
            dimension=Dimension.FEASIBILITY,
            score=4.0,
            confidence=0.9,
            evidence_ids=["card_0001#c4"],
            rubric_version="r1",
            model="scorer-v1",
        ),
        DimensionScore(
            dimension=Dimension.RISK,
            score=3.5,
            confidence=0.9,
            evidence_ids=["card_0001#c5"],
            rubric_version="r1",
            model="scorer-v1",
        ),
        DimensionScore(
            dimension=Dimension.LEARNING,
            score=4.5,
            confidence=0.9,
            evidence_ids=["card_0001#c6"],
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


class FakeOrchestratorClient:
    def __init__(self) -> None:
        self._runs: dict[str, dict[str, object]] = {}
        self.forwarded: list[tuple[str, dict[str, object]]] = []

    def _start(self, run_id: str, payload: dict[str, object]) -> dict[str, object]:
        run: dict[str, object] = {
            "run_id": run_id,
            "status": "completed",
            "result": canned_verdict().model_dump(mode="json"),
        }
        self._runs[run_id] = run
        self.forwarded.append((run_id, payload))
        return run

    def start_discover(
        self, run_id: str, user_id: str, query: str
    ) -> dict[str, object]:
        return self._start(
            run_id, {"kind": "discover", "user_id": user_id, "query": query}
        )

    def start_validate(
        self, run_id: str, user_id: str, idea_id: str, idea_text: str
    ) -> dict[str, object]:
        return self._start(
            run_id,
            {
                "kind": "validate",
                "user_id": user_id,
                "idea_id": idea_id,
                "idea_text": idea_text,
            },
        )

    def get_run(self, run_id: str) -> dict[str, object] | None:
        return self._runs.get(run_id)

    def stream_events(self, run_id: str) -> Iterator[StreamEvent]:
        del run_id
        now = datetime.now(UTC)
        sequence: list[tuple[str, str, dict[str, object], float]] = [
            ("agent_started", "orchestrator", {"step": "analysis"}, 0.0),
            ("tool_call", "scout", {"tool": "search", "query": "student ideas"}, 0.0),
            ("tool_call", "scout", {"tool": "fetch", "items": 3}, 0.0),
            ("spend", "orchestrator", {"delta_usd": 0.01}, 0.01),
            ("spend", "orchestrator", {"delta_usd": 0.02}, 0.03),
            ("approval_needed", "orchestrator", {"estimated_cost": 0.03}, 0.03),
            ("done", "verdict", {"verdict": "GO"}, 0.03),
        ]
        for offset, (event_type, agent, detail, cost) in enumerate(sequence):
            yield StreamEvent(
                type=event_type,  # type: ignore[arg-type]
                agent=agent,
                detail=detail,
                cost_usd_total=cost,
                ts=now + timedelta(milliseconds=offset),
            )

    def answer(
        self, run_id: str, question_id: str, answer: str
    ) -> dict[str, object]:
        return {"run_id": run_id, "question_id": question_id, "accepted": bool(answer)}

    def approve(self, run_id: str, approve: bool) -> dict[str, object]:
        return {"run_id": run_id, "accepted": approve}

    def challenge(self, idea_id: str, claim_id: str) -> dict[str, object]:
        return {"idea_id": idea_id, "claim_id": claim_id, "accepted": True}

    def whatif(
        self,
        idea_id: str,
        version: int,
        dimension: Dimension,
        new_score: float,
    ) -> Verdict:
        verdict = canned_verdict(idea_id, version)
        updated_scores = [
            score.model_copy(update={"score": new_score})
            if score.dimension == dimension
            else score
            for score in verdict.scores
        ]
        old_score = next(
            score.score for score in verdict.scores if score.dimension == dimension
        )
        if old_score is None:
            raise ValueError("Canned verdict is missing a dimension score")
        revised_score = verdict.score
        if revised_score is not None:
            revised_score += verdict.weights[dimension] * (new_score - old_score) / 5
        revised_verdict = (
            "GO"
            if revised_score is not None and revised_score >= 70
            else "PIVOT"
            if revised_score is not None and revised_score >= 50
            else "NO-GO"
        )
        stable = revised_score is not None and revised_score >= 73.5
        return verdict.model_copy(
            update={
                "scores": updated_scores,
                "score": revised_score,
                "verdict": revised_verdict,
                "stability": "STABLE" if stable else "BORDERLINE",
                "sensitivity": Sensitivity(
                    runs=14,
                    flipped=not stable,
                    flips=[] if stable else verdict.sensitivity.flips,
                ),
            }
        )


class HttpOrchestratorClient:
    def __init__(self, base_url: str, timeout_seconds: float = 10.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = httpx.Timeout(timeout_seconds)
        self._client = httpx.Client(timeout=self._timeout)

    def _request(
        self, method: str, path: str, payload: dict[str, object] | None = None
    ) -> dict[str, object]:
        last_error: Exception | None = None
        for attempt in range(2):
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
                if attempt == 1 or (
                    isinstance(exc, httpx.HTTPStatusError)
                    and exc.response.status_code < 500
                ):
                    raise
        raise RuntimeError("Orchestrator request failed") from last_error

    def start_discover(
        self, run_id: str, user_id: str, query: str
    ) -> dict[str, object]:
        return self._request(
            "POST",
            "/runs/discover",
            {"run_id": run_id, "user_id": user_id, "query": query},
        )

    def start_validate(
        self, run_id: str, user_id: str, idea_id: str, idea_text: str
    ) -> dict[str, object]:
        return self._request(
            "POST",
            "/runs/validate",
            {
                "run_id": run_id,
                "user_id": user_id,
                "idea_id": idea_id,
                "idea_text": idea_text,
            },
        )

    def get_run(self, run_id: str) -> dict[str, object] | None:
        return self._request("GET", f"/runs/{run_id}")

    def stream_events(self, run_id: str) -> Iterator[StreamEvent]:
        for attempt in range(2):
            yielded = False
            try:
                with self._client.stream(
                    "GET", f"{self._base_url}/runs/{run_id}/events"
                ) as response:
                    response.raise_for_status()
                    data_lines: list[str] = []
                    for line in response.iter_lines():
                        if line.startswith("data:"):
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

    def challenge(self, idea_id: str, claim_id: str) -> dict[str, object]:
        return self._request(
            "POST", f"/ideas/{idea_id}/challenge", {"claim_id": claim_id}
        )

    def whatif(
        self,
        idea_id: str,
        version: int,
        dimension: Dimension,
        new_score: float,
    ) -> Verdict:
        body = self._request(
            "POST",
            f"/ideas/{idea_id}/whatif",
            {
                "version": version,
                "dimension": dimension.value,
                "new_score": new_score,
            },
        )
        return Verdict.model_validate(body)

    def close(self) -> None:
        self._client.close()
