from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from math import log, sqrt
import re
from typing import Literal

from pydantic import BaseModel, Field

from schemas import EvidenceItem, IdeaCard
from services.agentops.src.calls import Calls
from services.critic.src.check import keywords, normalize_text
from services.tools.src.security import sanitize
from services.validators.src.scoring import QUERY_FILLER, sanitize_evidence, search_results


class CardSource(BaseModel):
    published_at: datetime | None = None


class InventoryItem(BaseModel):
    card: IdeaCard
    sources: list[CardSource] = Field(default_factory=list)


class CardPage(BaseModel):
    items: list[InventoryItem] = Field(max_length=100)
    next_after: str | None = None


@dataclass(frozen=True)
class Niche:
    name: str
    members: tuple[InventoryItem, ...]
    monthly: dict[str, int]
    label: Literal["rising", "flat", "saturated"]
    growth: float

    def report(self) -> dict[str, object]:
        return {"name": self.name, "cards": len(self.members), "monthly": self.monthly,
                "label": self.label, "growth": self.growth}


@dataclass(frozen=True)
class Gap:
    name: str
    evidence: tuple[EvidenceItem, ...]
    trend_growth: float | None = None


def clean_inventory(item: InventoryItem) -> InventoryItem | None:
    fields = {}
    for name, value in {
        "name": item.card.name, "summary": item.card.summary, "problem": item.card.problem,
        "text": item.card.text, "customer": item.card.customer,
        "niche_tags": " ".join(item.card.niche_tags),
    }.items():
        safe, changes = sanitize(normalize_text(value), 1200)
        if "instruction_removed" in changes:
            return None
        fields[name] = safe
    card = item.card.model_copy(update={**fields, "niche_tags": fields["niche_tags"].split()})
    return item.model_copy(update={"card": card})


def month_keys(now: datetime, count: int = 6) -> list[str]:
    current = now.astimezone(UTC)
    index = current.year * 12 + current.month - 1
    # Exclude the partial current month.
    return [f"{month // 12:04d}-{month % 12 + 1:02d}" for month in range(index - count, index)]


def trend(
    members: list[InventoryItem], now: datetime,
) -> tuple[dict[str, int], Literal["rising", "flat", "saturated"], float]:
    counts = dict.fromkeys(month_keys(now), 0)
    for item in members:
        dates = [source.published_at for source in item.sources if source.published_at]
        if not dates and item.card.published_at:
            dates = [item.card.published_at]
        for month in {date.strftime("%Y-%m") for date in dates} & counts.keys():
            counts[month] += 1
    totals = list(counts.values())
    previous, recent = sum(totals[:3]), sum(totals[3:])
    growth = (recent - previous) / max(previous, 1)
    if recent >= 3 and growth >= 0.5:
        label: Literal["rising", "flat", "saturated"] = "rising"
    elif recent >= 6 and growth < 0.25:
        label = "saturated"
    else:
        label = "flat"
    return counts, label, growth


def cosine(left: dict[str, float], right: dict[str, float]) -> float:
    numerator = sum(value * right.get(term, 0.0) for term, value in left.items())
    denominator = sqrt(sum(value ** 2 for value in left.values())
                       * sum(value ** 2 for value in right.values()))
    return numerator / denominator if denominator else 0.0


def cluster(inventory: list[InventoryItem], now: datetime) -> list[Niche]:
    documents = [
        (item, Counter(
            list(keywords(item.card.name)) * 3 + list(keywords(" ".join(item.card.niche_tags))) * 3
            + list(keywords(f"{item.card.summary} {item.card.text}")),
        )) for item in sorted(inventory, key=lambda row: row.card.id)
    ]
    frequency = Counter(term for _, words in documents for term in words)
    groups: list[tuple[dict[str, float], list[InventoryItem]]] = []
    for item, words in documents:
        vector = {term: times * log(1 + len(documents) / frequency[term]) for term, times in words.items()}
        if not vector:
            continue
        scores = [cosine(vector, center) for center, _ in groups]
        best = max(range(len(scores)), key=scores.__getitem__) if scores else None
        if best is not None and scores[best] >= 0.23:
            center, members = groups[best]
            for term, value in vector.items():
                center[term] = center.get(term, 0.0) + value
            members.append(item)
        else:
            groups.append((vector, [item]))
    niches = []
    for center, members in groups:
        terms = sorted(center, key=lambda term: (-center[term], term))
        name = " ".join(terms[:2])
        monthly, label, growth = trend(members, now)
        niches.append(Niche(name, tuple(members), monthly, label, growth))
    return sorted(niches, key=lambda niche: (-len(niche.members), niche.name))


class NicheCoverage(BaseModel):
    niches: dict[str, int]


def matching_tags(niches: dict[str, int], query: str) -> list[str]:
    tokens = keywords(query)
    matched = []
    for tag, count in niches.items():
        if count < 3 or not re.fullmatch(r"[\w-]{1,80}", tag):
            continue
        terms = keywords(tag.replace("-", " "))
        if terms - QUERY_FILLER and terms <= tokens:
            matched.append((tag, len(terms), count))
    return [tag for tag, _, _ in sorted(matched, key=lambda value: (-value[1], -value[2], value[0]))[:3]]


async def inventory(calls: Calls, parent: str, tags: list[str]) -> list[InventoryItem]:
    cards: dict[str, InventoryItem] = {}
    cursor = None
    seen: set[str] = set()
    filters: tuple[str | None, ...] = tuple(tags) or (None, None, None)
    for tag in filters:
        params: dict[str, str | int] = {"limit": 40}
        if tag is not None:
            params["niches"] = tag
        elif cursor is not None:
            params["after"] = cursor
        page = await calls.request("analyst", "kb", "/cards", CardPage.model_validate,
                                   parent=parent, params=params, pages=1)
        if page is None:
            break
        for item in page.items:
            safe = clean_inventory(item)
            if safe is None:
                calls.trace.record("critic", parent=parent, output={"blocked_injection": True,
                                   "card_id": item.card.id})
            else:
                cards[item.card.id] = safe
        if tag is None:
            cursor = page.next_after
            if cursor is None or cursor in seen:
                break
            seen.add(cursor)
    return list(cards.values())


async def find_gaps(calls: Calls, query: str, interests: list[str], now: datetime, parent: str) -> list[Gap]:
    calls.emit("agent_started", "analyst", {"step": "niche trends"})
    step = calls.trace.record("analyst", parent=parent, inputs={"query": query, "interests": interests})
    coverage = await calls.request("analyst", "kb", "/coverage", NicheCoverage.model_validate,
                                   parent=step, pages=1)
    tags = matching_tags(coverage.niches, query) if coverage is not None else []
    cards = await inventory(calls, step, tags)
    niches = cluster(cards, now)
    relevant = keywords(query) - QUERY_FILLER
    relevant_niches = [niche for niche in niches if keywords(niche.name) & relevant]
    ranked = sorted(relevant_niches, key=lambda niche: (
        -len(keywords(niche.name) & relevant), niche.label == "saturated", -len(niche.members), niche.name,
    ))
    topics: list[tuple[str, str | None, float]] = []
    for tag in tags:
        matching = [item for item in cards if tag in item.card.niche_tags]
        if matching:
            _, _, growth = trend(matching, now)
            topics.append((tag.replace("-", " "), tag, growth))
    if not topics:
        topics = [(niche.name, None, niche.growth) for niche in ranked[:5]]
    gaps: list[Gap] = []
    for name, topic_filter, growth in topics:
        payload: dict[str, object] = {"query": f"{name} {query}"[:500], "k": 10}
        if topic_filter is not None:
            payload["niches"] = [topic_filter]
        evidence = await calls.request(
            "gap_analysis", "kb", "/search", search_results, parent=step, pages=1,
            payload=payload,
        )
        clean = sanitize_evidence(calls, step, evidence or [])
        if clean:
            gaps.append(Gap(name, tuple(clean), growth))
    calls.trace.record("analyst", parent=step, output={
        "inventory_tags": tags,
        "niches": [niche.report() for niche in niches],
        "gaps": [{"name": gap.name, "evidence_ids": [item.evidence_id for item in gap.evidence]}
                 for gap in gaps],
    })
    return gaps
