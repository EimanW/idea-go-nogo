import asyncio
from collections import Counter
from collections.abc import Coroutine
from datetime import UTC, datetime, timedelta
import re
from typing import Any, TypeVar

from pydantic import TypeAdapter

from schemas import Dimension, DimensionScore, EvidenceItem, StudentProfile
from schemas.acquisition import ScoutResponse
from services.agentops.src.calls import Calls
from services.critic.src.check import clean_evidence, delimited_quote, keywords

from .calibration import calibrate_feasibility, estimate_feasibility

QUERY_FILLER = frozenset(
    "build building deliver make prototype first scope audience users using product project student "
    "team teams platform workflow tool application one initial include requires should app service term".split()
)
PROVIDERS = frozenset({"github", "hackernews", "stackexchange"})
EVIDENCE_LIST = TypeAdapter(list[EvidenceItem])
ABSTENTION_REASON = re.compile(
    r"\b(?:no supporting evidence|insufficient evidence|not enough evidence|no relevant evidence)\b",
    re.IGNORECASE,
)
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


T = TypeVar("T")


async def gather(*work: Coroutine[Any, Any, T]) -> list[T]:
    tasks = [asyncio.create_task(item) for item in work]
    try:
        return list(await asyncio.gather(*tasks))
    except BaseException:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise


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


def retrieval_query(title: str, description: str, niche: str = "") -> tuple[str, set[str]]:
    anchors = keywords(f"{title} {niche}") - QUERY_FILLER
    words = Counter(re.findall(r"[^\W_]{3,}", description.casefold()))
    eligible = keywords(description) - anchors - QUERY_FILLER
    terms = [term for term, _ in sorted(words.items(), key=lambda item: (-item[1], item[0]))
             if term in eligible][:4]
    return f"{title} {niche} {' '.join(terms)}".strip()[:500], anchors or set(terms)


def merge_evidence(*groups: list[EvidenceItem]) -> list[EvidenceItem]:
    cards: set[str] = set()
    urls: set[str] = set()
    selected = []
    for group in groups:
        for item in group:
            if item.card_id in cards or item.url in urls:
                continue
            cards.add(item.card_id)
            urls.add(item.url)
            selected.append(item)
    return selected


async def acquire(
    calls: Calls, title: str, description: str, parent: str, *, now: datetime | None = None,
    niche: str = "", seeds: list[EvidenceItem] | None = None, include_trend: bool = True,
) -> tuple[list[EvidenceItem], float | None]:
    query, anchors = retrieval_query(title, description, niche)
    until = now or datetime.now(UTC)
    boundary = until - timedelta(days=30)
    previous = boundary - timedelta(days=30)
    work = [
        calls.request("scout", "scouts", "/scout", scout_results, parent=parent, pages=6,
                      payload={"idea_title": title[:180], "description": f"{niche} {description}".strip()[:4000]}),
        calls.request("retrieval", "kb", "/search", search_results, parent=parent, pages=1,
                      payload={"query": query, "k": 20}),
    ]
    if include_trend:
        work.extend(
            calls.request("trend", "kb", "/search", search_results, parent=parent, pages=1,
                          payload={"query": query, "k": 20, "published_after": start.isoformat(),
                                   "published_before": end.isoformat()})
            for start, end in ((boundary, until), (previous, boundary))
        )
    results = await gather(*work)
    scout, kb = results[:2]
    evidence = merge_evidence(
        sanitize_evidence(calls, parent, [*(seeds or []), *(scout or []), *(kb or [])])
    )
    growth = None
    if include_trend:
        recent, prior = results[2:]
        clean_recent = merge_evidence(sanitize_evidence(calls, parent, recent or []))
        clean_prior = merge_evidence(sanitize_evidence(calls, parent, prior or []))
        if recent is not None and prior is not None:
            growth = (len(clean_recent) - len(clean_prior)) / max(len(clean_prior), 1)
        evidence = merge_evidence(evidence, clean_recent, clean_prior)

    platforms = {item.source.casefold() for item in evidence}
    if "kb" in calls.urls and (len(platforms) < 2 or len(evidence) < 3):
        extra = await calls.request(
            "retrieval", "kb", "/search", search_results, parent=parent, pages=1,
            payload={"query": query, "k": 12, "sources": sorted(PROVIDERS - platforms) if len(platforms) < 2 else []},
        )
        relevant = [item for item in sanitize_evidence(calls, parent, extra or [])
                    if anchors and len(anchors & keywords(item.quote)) >= min(2, len(anchors))]
        evidence = merge_evidence(evidence, relevant)
    return evidence, growth


def abstain(dimension: Dimension, features: dict[str, float], reason: str) -> DimensionScore:
    return DimensionScore(
        dimension=dimension, score=None, confidence=0.0, evidence_ids=[], reason=reason,
        features=features, rubric_version=f"{dimension}@v1", model="abstain",
    )


def validate_score(
    body: dict[str, object], dimension: Dimension, citations_by_alias: dict[str, str],
    features: dict[str, float],
) -> DimensionScore:
    score = DimensionScore.model_validate({**body, "dimension": dimension, "features": features})
    if score.rubric_version != f"{dimension}@v1":
        raise ValueError("Unexpected scorer rubric")
    citations = set(score.evidence_ids)
    if citations - citations_by_alias.keys() or len(citations) != len(score.evidence_ids) or len(score.reason) > 2000:
        raise ValueError("Invalid citations or reason")
    if score.score is None:
        if citations:
            raise ValueError("Abstention must have no citations")
    elif (not citations or score.score * 2 % 1 or not score.reason.strip()
          or ABSTENTION_REASON.search(score.reason)):
        raise ValueError("Unsupported dimension score")
    reason = re.sub(r"card_0001#c[0-9]+", lambda match: citations_by_alias.get(
        match.group(), match.group(),
    ), score.reason)
    return score.model_copy(update={
        "evidence_ids": [citations_by_alias[citation] for citation in score.evidence_ids],
        "reason": reason,
    })


def model_sample(title: str, description: str, evidence: list[EvidenceItem]) -> list[EvidenceItem]:
    title_terms = keywords(title)
    description_terms = keywords(description) - title_terms
    ranked = sorted(evidence, key=lambda item: (
        -3 * len(title_terms & keywords(item.quote)),
        -len(description_terms & keywords(item.quote)),
    ))
    selected: list[EvidenceItem] = []
    for item in ranked:
        if item.source.casefold() not in {existing.source.casefold() for existing in selected}:
            selected.append(item)
    selected.extend(item for item in ranked if item not in selected)
    return selected[:5]


async def score_dimensions(
    calls: Calls, title: str, description: str, profile: StudentProfile,
    evidence: list[EvidenceItem], features: dict[str, float], parent: str,
) -> list[DimensionScore]:
    # Keep model context below M10's local limit and allow the model to cite only its input.
    sample = model_sample(title, description, evidence)
    # The tuned model was trained on compact citation IDs. Public IDs are longer
    # and can be truncated during generation. Only map aliases supplied to M10.
    aliases = {f"card_0001#c{index}": item.evidence_id for index, item in enumerate(sample)}
    cards = [
        {**item.model_dump(mode="json"), "evidence_id": alias,
         "quote": delimited_quote(item.quote[:300])}
        for alias, item in zip(aliases, sample, strict=True)
    ]
    model_profile = profile.model_dump(mode="json")
    model_profile["skills"] = profile.skills[:12]

    async def score_one(dimension: Dimension, agent: str, step: str) -> DimensionScore:
        dimension_features = {k: features[k] for k in FEATURES[dimension] if k in features}
        result = None
        if cards:
            context = ", ".join(f"{name}={value:g}" for name, value in dimension_features.items())
            result = await calls.request(
                agent, "scorer", "/score",
                lambda body: validate_score(body, dimension, aliases, dimension_features),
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
        if dimension is Dimension.FEASIBILITY:
            estimate = estimate_feasibility(title, description, features.get("available_hours", 0), evidence)
            result = calibrate_feasibility(result, estimate)
        calls.trace.record(agent, parent=step, output={
            "dimension": dimension.value, "fallback": result.score is None,
            "score": result.model_dump(mode="json"),
        })
        return result

    async def score_group(agent: str, dimensions: tuple[Dimension, ...]) -> list[DimensionScore]:
        calls.emit("agent_started", agent, {"dimensions": [dimension.value for dimension in dimensions]})
        step = calls.trace.record(agent, parent=parent, inputs={"dimensions": dimensions})
        return await gather(*(score_one(dimension, agent, step) for dimension in dimensions))

    groups = await gather(*(score_group(agent, dimensions) for agent, dimensions in VALIDATORS.items()))
    by_dimension = {score.dimension: score for group in groups for score in group}
    return [by_dimension[dimension] for dimension in Dimension]
