from datetime import UTC, datetime
from pathlib import Path

from schemas import Dimension, DimensionScore, EvidenceItem
from services.validators.src.calibration import calibrate_feasibility, estimate_feasibility
from services.validators.src.scoring import merge_evidence, retrieval_query


def evidence() -> EvidenceItem:
    return EvidenceItem(
        evidence_id="card_example#c1", card_id="card_example", quote="An open-source library room calendar.",
        source="github", url="https://example.com/calendar", retrieved_at=datetime.now(UTC),
    )


def test_calibration_corrects_cited_collapse_with_capacity_and_reference() -> None:
    item = evidence()
    raw = DimensionScore(
        dimension=Dimension.FEASIBILITY, score=1, confidence=0.7, evidence_ids=[item.evidence_id],
        rubric_version="feasibility@v1", model="fixture",
    )
    estimate = estimate_feasibility("Library room calendar", "A static calendar", 100, [item])
    calibrated = calibrate_feasibility(raw, estimate)
    assert calibrated.score == 3
    assert calibrated.confidence == raw.confidence
    assert calibrated.features["raw_model_score"] == 1
    too_big = estimate_feasibility("Library room calendar", "Global marketplace with payroll", 72, [item])
    assert calibrate_feasibility(raw, too_big) == raw
    abstaining = raw.model_copy(update={"score": None, "evidence_ids": []})
    assert calibrate_feasibility(abstaining, estimate) == abstaining
    no_analogy = estimate_feasibility("Physics simulation", "Small prototype", 100, [item])
    assert calibrate_feasibility(raw, no_analogy) == raw


def test_single_generic_title_word_gives_no_boost() -> None:
    raw = DimensionScore(
        dimension=Dimension.FEASIBILITY, score=1, confidence=0.7, evidence_ids=["card_example#c1"],
        rubric_version="feasibility@v1", model="fixture",
    )
    unrelated = evidence().model_copy(update={"quote": "An open-source calendar library for game servers."})
    # One shared term ("calendar") from a one-word title, nothing in the description.
    one_word = estimate_feasibility("Calendar", "Plan lectures", 100, [unrelated])
    assert one_word.reference is None
    assert calibrate_feasibility(raw, one_word) == raw
    # Two shared terms, but both from the description and none from the title: no boost.
    desc_only = estimate_feasibility("Planner", "Library calendar", 100,
                                     [unrelated.model_copy(update={"quote": "open-source library calendar"})])
    assert desc_only.reference is None
    # One title term plus one description term is a real analogue.
    both = estimate_feasibility("Calendar", "Library rooms", 100,
                                [unrelated.model_copy(update={"quote": "open-source library calendar"})])
    assert both.reference is not None


def test_retrieval_query_and_card_merge() -> None:
    query, anchors = retrieval_query("Library calendar", "Student team builds a local timetable", "room scheduling")
    assert {"library", "calendar", "room", "scheduling"} <= anchors
    assert "timetable" in query
    item = evidence()
    changed_chunk = item.model_copy(update={"evidence_id": "card_example#c2", "quote": "A second chunk."})
    assert merge_evidence([item], [changed_chunk]) == [item]


def test_acquisition_tops_up_independent_platform_with_relevant_canonical_card(tmp_path: Path) -> None:
    import asyncio
    import json

    import httpx

    from services.agentops.src.budget import Budget, RunLimits
    from services.agentops.src.calls import Calls
    from services.agentops.src.trace import Tracer, TraceStore
    from services.validators.src.scoring import acquire

    same = evidence()
    other = same.model_copy(update={
        "card_id": "card_other", "evidence_id": "card_other#c0", "source": "stackexchange",
        "url": "https://example.org/calendar", "quote": "I need a calendar for a library room.",
    })
    irrelevant = other.model_copy(update={
        "card_id": "card_bad", "evidence_id": "card_bad#c0",
        "url": "https://example.org/other", "quote": "Mining tools for geology.",
    })

    def respond(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if request.url.host == "scouts":
            return httpx.Response(200, json={"evidence": [same.model_dump(mode="json")], "sufficient": False,
                                             "status": "partial", "sources": {}})
        if "sources" not in payload:
            assert payload["k"] == 20
            return httpx.Response(200, json={"evidence": [same.model_dump(mode="json")]})
        assert payload["sources"] == ["hackernews", "stackexchange"]
        return httpx.Response(200, json={"evidence": [item.model_dump(mode="json") for item in (other, irrelevant)]})

    async def check() -> None:
        limits = RunLimits.load(Path("config/orchestration.json"))
        budget = Budget(limits)
        budget.authorize_extension()
        trace = Tracer(TraceStore(tmp_path), "diverse", {})
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            result, trend = await acquire(
                Calls(client, {"kb": "http://kb", "scouts": "http://scouts"}, budget, trace, lambda *_: None),
                "Library calendar", "Students need a room calendar", "parent", include_trend=False,
            )
        assert [item.evidence_id for item in result] == [same.evidence_id, other.evidence_id]
        assert trend is None
        assert budget.used.pages == 8

    asyncio.run(check())
