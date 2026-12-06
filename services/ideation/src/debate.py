from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256

from schemas import EvidenceItem, IdeaCard, StudentProfile
from services.agentops.src.budget import Allowance
from services.agentops.src.calls import Calls
from services.analyst.src.trends import Gap
from services.critic.src.check import keywords

PATTERNS: tuple[tuple[str, str, str], ...] = (
    ("Checklist", "walk through one recurring task", "manual repeated checklist steps process"),
    ("Digest", "review recurring updates in one place", "notification updates monitoring alert digest"),
    ("Comparator", "compare a small set of options", "compare pricing options alternative recommendations"),
    ("Offline Notebook", "record one workflow offline and export it", "offline network privacy log record"),
    ("Tracker", "track one recurring problem over time", "track tracking status schedule recurring"),
    ("Directory", "find a small set of relevant resources", "find search discovery resources directory"),
)


@dataclass(frozen=True)
class Proposal:
    card: IdeaCard
    gap: Gap
    citations: tuple[EvidenceItem, ...]


def propose(
    gap: Gap, profile: StudentProfile, anchor: EvidenceItem, run_id: str,
    now: datetime, round_number: int, occupied: set[str],
) -> Proposal | None:
    excerpt = anchor.quote.split(" — ", 1)[0][:95]
    cue = keywords(anchor.quote)
    options = sorted(PATTERNS, key=lambda pattern: -len(keywords(pattern[2]) & cue))
    focus = gap.name[:55].title()
    pattern = next((item for item in options[round_number - 1:] if f"{focus} {item[0]}" not in occupied), None)
    if pattern is None:
        return None
    name, action, _ = pattern
    title = f"{focus} {name}"
    delivery = {
        "startup": "a prototype for interviews with one user group",
        "portfolio": "a portfolio prototype with a small demonstration dataset",
        "course_project": "a course prototype with one measurable workflow",
    }[profile.goal]
    skills = f" using {', '.join(profile.skills[:2])}" if profile.skills else ""
    scope = "a single-user local prototype" if profile.compute == "laptop" or profile.weeks_available < 6 else delivery
    summary = f"Build {scope}{skills} to {action} for {gap.name} users."
    idea_id = "idea-" + sha256(f"{run_id}:{title}".encode()).hexdigest()[:20]
    card = IdeaCard(
        id=idea_id, name=title, summary=summary, problem=excerpt,
        customer=f"People working on {gap.name}", niche_tags=[gap.name], stage="concept",
        funding_usd=None, source=anchor.source, url=anchor.url, published_at=None, fetched_at=now,
        text=f"{summary} The starting evidence describes: {excerpt}",
    )
    citations = (anchor, *(item for item in gap.evidence if item.evidence_id != anchor.evidence_id) )
    return Proposal(card, gap, citations[:5])


def objection(proposal: Proposal) -> EvidenceItem | None:
    name = keywords(proposal.card.name)
    for item in proposal.citations:
        existing_title = keywords(item.quote.split(" — ", 1)[0][:100])
        if name and name <= existing_title and item.source.casefold() == "github":
            return item
    return None


async def debate(
    calls: Calls, gaps: list[Gap], profile: StudentProfile, now: datetime, parent: str,
) -> list[Proposal]:
    accepted: list[Proposal] = []
    occupied: set[str] = set()
    candidates = [
        (gap, gap.evidence[index]) for index in range(2)
        for gap in gaps if index < len(gap.evidence)
    ][:10]
    for agent in ("ideator", "gap_analyst", "skeptic"):
        calls.emit("agent_started", agent, {"max_rounds": 2})
    for gap, anchor in candidates:
        for round_number in (1, 2):
            allowance = Allowance(steps=3)
            if calls.reserve is not None:
                await calls.reserve(allowance)
            else:
                calls.budget.reserve(allowance)
            proposal = propose(gap, profile, anchor, calls.trace.run_id, now, round_number, occupied)
            step = calls.trace.record(
                "ideator", parent=parent, inputs={"round": round_number},
                output={"proposal": proposal.card.model_dump(mode="json") if proposal else None},
            )
            if proposal is None:
                break
            citations = [item.evidence_id for item in proposal.citations]
            gap_step = calls.trace.record("gap_analyst", parent=step, output={"evidence_ids": citations})
            defeated = objection(proposal)
            calls.trace.record("skeptic", parent=gap_step, output={
                "accepted": defeated is None, "round": round_number,
                "defeating_evidence_id": defeated.evidence_id if defeated else None,
            })
            if defeated is None:
                occupied.add(proposal.card.name)
                accepted.append(proposal)
                break
        if len(accepted) == 5:
            break
    return accepted
