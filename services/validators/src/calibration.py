"""Bounded feasibility calibration using student capacity and implementation evidence."""

from dataclasses import dataclass
import re

from schemas import DimensionScore, EvidenceItem
from services.critic.src.check import keywords

# Component allowances in team-hours. These are planning assumptions for a first
# release and do not estimate the completion time of any named product.
SCOPE_HOURS: tuple[tuple[int, re.Pattern[str]], ...] = (
    (32, re.compile(r"\b(?:integration|integrations|scrap(?:e|ing)|automated import|object recognition|forecasting)\b", re.I)),
    (48, re.compile(r"\b(?:real-time|live streaming|hardware|sensor network|wearable|dispatch|custom electronics)\b", re.I)),
    (56, re.compile(r"\b(?:payroll|payouts|billing|payments|marketplace|clinician|fraud|private transaction|medical records)\b", re.I)),
    (80, re.compile(r"\b(?:global|worldwide|citywide|across countries|across several|every student system|all sign languages)\b", re.I)),
    (64, re.compile(r"\b(?:no access|no partner|without institutional|no funded equipment|no sign language data)\b", re.I)),
)
IMPLEMENTATION = re.compile(
    r"\b(?:implemented|open[- ]source|prototype|we built|i built|we use|working version)\b",
    re.IGNORECASE,
)
UNSCOPED_TERMS = frozenset(
    "app platform tool build prototype student project system software online local using one course team".split()
)


@dataclass(frozen=True)
class FeasibilityEstimate:
    hours: int
    capacity: float
    reference: EvidenceItem | None


MIN_SHARED_TERMS = 2


def analogue_match(title_terms: frozenset[str] | set[str], domain: frozenset[str] | set[str],
                   quote_terms: frozenset[str] | set[str]) -> bool:
    """An implementation analogue needs two non-trivial shared terms, one from the title.

    The second term may come from the description. A single generic title word never
    qualifies, even when the title has only one non-trivial word.
    """
    shared = domain & quote_terms
    return len(shared) >= MIN_SHARED_TERMS and bool(title_terms & shared)


def estimate_feasibility(
    title: str, description: str, available_hours: float, evidence: list[EvidenceItem],
) -> FeasibilityEstimate:
    # Cap processing at the same idea budget as the validator and ignore filler
    # shared by unrelated student projects.
    scoped = f"{title} {description}"[:4000]
    hours = 40 + sum(cost for cost, pattern in SCOPE_HOURS if pattern.search(scoped))
    title_terms = keywords(title) - UNSCOPED_TERMS
    domain = title_terms | (keywords(description) - UNSCOPED_TERMS)
    reference = next((
        item for item in evidence
        if (item.source.casefold() == "github" or IMPLEMENTATION.search(item.quote))
        and analogue_match(title_terms, domain, keywords(item.quote))
    ), None)
    return FeasibilityEstimate(hours, available_hours, reference)


def calibrate_feasibility(score: DimensionScore, estimate: FeasibilityEstimate) -> DimensionScore:
    """Blend 40% cited M10 judgment with 60% capacity anchor when independently supported."""
    raw = score.score
    reference = estimate.reference
    if raw is None or not score.evidence_ids or reference is None or estimate.capacity < estimate.hours:
        return score
    margin = estimate.capacity / estimate.hours
    anchor = 4.5 if margin >= 2 else 3.5 if margin >= 1.3 else 3.0
    blended = round((0.4 * raw + 0.6 * anchor) * 2) / 2
    calibrated = min(raw + 2, max(raw - 2, blended))
    return score.model_copy(update={
        "score": calibrated,
        "evidence_ids": list(dict.fromkeys([*score.evidence_ids, reference.evidence_id])),
        "features": {
            **score.features, "raw_model_score": raw, "calibration_delta": calibrated - raw,
            "effort_estimate_hours": float(estimate.hours), "capacity_ratio": margin,
            "capacity_anchor": anchor,
        },
    })
