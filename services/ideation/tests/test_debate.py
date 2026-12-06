from datetime import UTC, datetime

from schemas import EvidenceItem, StudentProfile

from services.analyst.src.trends import Gap
from services.ideation.src.debate import objection, propose


def test_skeptic_defeats_duplicate_and_second_round_changes_scope() -> None:
    time = datetime(2026, 7, 1, tzinfo=UTC)
    profile = StudentProfile(
        user_id="student", skills=["SQLite"], hours_per_week=8, weeks_available=4,
        team_size=1, compute="laptop", goal="course_project", interests=[],
    )
    citation = EvidenceItem(
        evidence_id="card_demo#c0", card_id="card_demo",
        quote="Study Room Directory — find and search study room resources.",
        url="https://github.com/example/room", source="github", retrieved_at=time,
    )
    gap = Gap("study room", (citation,))
    first = propose(gap, profile, citation, "run", time, 1, set())
    assert first is not None and objection(first) == citation
    second = propose(gap, profile, citation, "run", time, 2, set())
    assert second is not None and objection(second) is None
    assert second.citations == (citation,)
    assert "SQLite" in second.card.summary
