from datetime import UTC, datetime

from schemas import IdeaCard

from services.analyst.src.trends import CardSource, InventoryItem, cluster


def item(index: int, name: str, tags: list[str], month: int) -> InventoryItem:
    date = datetime(2026, month, 1, tzinfo=UTC)
    return InventoryItem(
        card=IdeaCard(id=f"card_{index}", name=name, summary=name, problem="", customer="",
                      niche_tags=tags, stage="", funding_usd=None, source="github",
                      url="https://example.org", published_at=None, fetched_at=date, text=name),
        sources=[CardSource(published_at=date), CardSource(published_at=date)],
    )


def test_tfidf_clusters_and_counts_unique_cards_in_complete_months() -> None:
    niches = cluster([
        item(1, "Study room schedules", ["study", "room"], 5),
        item(2, "Study room access", ["study", "room"], 5),
        item(3, "Study room scheduling", ["study", "room"], 6),
        item(4, "Study room live map", ["study", "room"], 7),
        item(5, "Transit bus notifications", ["transit", "bus"], 6),
    ], datetime(2026, 7, 15, tzinfo=UTC))
    assert len(niches) == 2
    assert len(niches[0].members) == 4
    assert niches[0].monthly["2026-05"] == 2
    assert "2026-07" not in niches[0].monthly
    assert niches[0].label == "rising"


def test_inventory_tags_require_specific_requested_concepts() -> None:
    from services.analyst.src.trends import matching_tags

    assert matching_tags(
        {"inventory-management": 800, "project-management": 70, "time-tracking": 50,
         "kanban": 22, "nonsense!": 100},
        "Student project management, kanban and time tracking",
    ) == ["project-management", "time-tracking", "kanban"]
