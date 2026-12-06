import asyncio
from datetime import UTC, datetime, timedelta

from pydantic import TypeAdapter

from schemas import Dimension, DimensionScore, EvidenceItem, StudentProfile
from schemas.acquisition import ScoutResponse
from services.agentops.src.calls import Calls
from services.critic.src.check import clean_evidence, delimited_quote

EVIDENCE_LIST = TypeAdapter(list[EvidenceItem])
VALIDATORS: dict[str, tuple[Dimension, ...]] = {
    "demand": (Dimension.DEMAND_PAIN,),
    "competition": (Dimension.COMPETITION, Dimension.DIFFERENTIATION),
    "feasibility": (Dimension.FEASIBILITY, Dimension.LEARNING),
    "risk": (Dimension.RISK,),
}
FEATURES: dict[Dimension, tuple[str, ...]] = {
    Dimension.DEMAND_PAIN: ("n_sources", "platforms", "trend_growth"),
    Dimension.COMPETITION: ("competitor_count", "platforms"),
    Dimension.DIFFERENTIATION: ("competitor_count", "trend_growth"),
    Dimension.FEASIBILITY: ("available_hours", "n_sources"),
    Dimension.RISK: ("platforms", "n_sources"),
    Dimension.LEARNING: ("available_hours", "n_sources"),
}


def search_results(body: dict[str, object]) -> list[EvidenceItem]:
    return EVIDENCE_LIST.validate_python(body.get("evidence"))


def scout_results(body: dict[str, object]) -> list[EvidenceItem]:
    return ScoutResponse.model_validate(body).evidence


def sanitize_evidence(calls: Calls, parent: str, items: list[EvidenceItem]) -> list[EvidenceItem]:
    unique: dict[str, EvidenceItem] = {}
    for item in items:
        clean, blocked = clean_evidence(item)
        if blocked:
            calls.trace.record("critic", parent=parent, output={
                "blocked_injection": True, "evidence_id": item.evidence_id,
            })
        if clean is not None:
            unique.setdefault(clean.evidence_id, clean)
    return list(unique.values())


def source_features(
    evidence: list[EvidenceItem], profile: StudentProfile, trend_growth: float | None,
) -> dict[str, float]:
    features = {
        "n_sources": float(len({item.url for item in evidence})),
        "platforms": float(len({item.source.casefold() for item in evidence})),
        "competitor_count": float(len({item.card_id for item in evidence if item.source.casefold() == "github"})),
        "available_hours": profile.hours_per_week * profile.weeks_available * profile.team_size,
    }
    if trend_growth is not None:
        features["trend_growth"] = trend_growth
    return features


async def acquire(
    calls: Calls, title: str, description: str, parent: str, *, now: datetime | None = None,
) -> tuple[list[EvidenceItem], float | None]:
    query = f"{title} {description}"[:500]
    until = now or datetime.now(UTC)
    boundary = until - timedelta(days=30)
    previous = boundary - timedelta(days=30)
    scout, kb, recent, prior = await asyncio.gather(
        calls.request("scout", "scouts", "/scout", scout_results, parent=parent, pages=6,
                      payload={"idea_title": title[:180], "description": description[:4000]}),
        calls.request("retrieval", "kb", "/search", search_results, parent=parent, pages=1,
                      payload={"query": query, "k": 10}),
        calls.request("trend", "kb", "/search", search_results, parent=parent, pages=1,
                      payload={"query": query, "k": 20, "published_after": boundary.isoformat(),
                               "published_before": until.isoformat()}),
        calls.request("trend", "kb", "/search", search_results, parent=parent, pages=1,
                      payload={"query": query, "k": 20, "published_after": previous.isoformat(),
                               "published_before": boundary.isoformat()}),
    )
    clean_recent = sanitize_evidence(calls, parent, recent or [])
    clean_prior = sanitize_evidence(calls, parent, prior or [])
    growth = None if recent is None or prior is None else (
        (len(clean_recent) - len(clean_prior)) / max(len(clean_prior), 1)
    )
    evidence = sanitize_evidence(calls, parent, [*(kb or []), *(scout or [])])
    combined = {item.evidence_id: item for item in [*evidence, *clean_recent, *clean_prior]}
    return list(combined.values()), growth


def abstain(dimension: Dimension, features: dict[str, float], reason: str) -> DimensionScore:
    return DimensionScore(
        dimension=dimension, score=None, confidence=0.0, evidence_ids=[], reason=reason,
        features=features, rubric_version=f"{dimension}@v1", model="abstain",
    )


def validate_score(
    body: dict[str, object], dimension: Dimension, available: set[str], features: dict[str, float],
) -> DimensionScore:
    score = DimensionScore.model_validate({**body, "dimension": dimension, "features": features})
    if score.rubric_version != f"{dimension}@v1":
        raise ValueError("Unexpected scorer rubric")
    citations = set(score.evidence_ids)
    if citations - available or len(citations) != len(score.evidence_ids) or len(score.reason) > 2000:
        raise ValueError("Invalid citations or reason")
    if score.score is None:
        if citations:
            raise ValueError("Abstention must have no citations")
    elif not citations or score.score * 2 % 1 or not score.reason.strip():
        raise ValueError("Unsupported dimension score")
    return score


async def score_dimensions(
    calls: Calls, title: str, description: str, profile: StudentProfile,
    evidence: list[EvidenceItem], features: dict[str, float], parent: str,
) -> list[DimensionScore]:
    # Keep model context below M10's local limit and allow the model to cite only its input.
    sample = evidence[:5]
    cards = [
        {**item.model_dump(mode="json"), "quote": delimited_quote(item.quote[:300])}
        for item in sample
    ]
    available = {item.evidence_id for item in sample}
    model_profile = profile.model_dump(mode="json")
    model_profile["skills"] = profile.skills[:12]

    async def score_one(dimension: Dimension, agent: str, step: str) -> DimensionScore:
        dimension_features = {k: features[k] for k in FEATURES[dimension] if k in features}
        result = None
        if cards:
            context = ", ".join(f"{name}={value:g}" for name, value in dimension_features.items())
            result = await calls.request(
                agent, "scorer", "/score",
                lambda body: validate_score(body, dimension, available, dimension_features),
                parent=step, model=True, payload={
                    "rubric": f"{dimension}@v1", "dimension": dimension.value,
                    "idea": {"title": title[:180],
                             "description": f"{description[:600]}\nComputed signals: {context}."},
                    "profile": model_profile, "evidence": cards,
                },
            )
        if result is None:
            reason = "Scorer unavailable or returned invalid output." if cards else "No usable citations."
            result = abstain(dimension, dimension_features, reason)
        calls.trace.record(agent, parent=step, output={
            "dimension": dimension.value, "fallback": result.score is None,
            "score": result.model_dump(mode="json"),
        })
        return result

    async def score_group(agent: str, dimensions: tuple[Dimension, ...]) -> list[DimensionScore]:
        calls.emit("agent_started", agent, {"dimensions": [dimension.value for dimension in dimensions]})
        step = calls.trace.record(agent, parent=parent, inputs={"dimensions": dimensions})
        return list(await asyncio.gather(*(score_one(dimension, agent, step) for dimension in dimensions)))

    groups = await asyncio.gather(*(score_group(agent, dimensions) for agent, dimensions in VALIDATORS.items()))
    by_dimension = {score.dimension: score for group in groups for score in group}
    return [by_dimension[dimension] for dimension in Dimension]
