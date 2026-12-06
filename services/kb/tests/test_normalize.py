from pathlib import Path
from datetime import datetime, timezone

from schemas.acquisition import Provenance, Source, SourceRecord

from jobs.ingestion.chunks import chunk_record
from jobs.ingestion.normalize import digest, normalize


def record(
    source: Source = Source.GITHUB, identity: str = "67",
    url: str = "https://github.com/example/calendar",
    title: str = "example/calendar",
    summary: str = "Reserve study rooms with a shared calendar and availability checks.",
    related: str | None = None,
) -> SourceRecord:
    return SourceRecord(
        card_id="card_" + digest(f"{source}:{identity}")[:24], source=source, source_id=identity,
        canonical_url=url, title=title, summary=summary, published_at=None,
        fetched_at=datetime(2026, 11, 10, tzinfo=timezone.utc), tags=["calendar"],
        content_hash=digest(f"{title}\n{summary}"),
        provenance=Provenance(
            endpoint="https://api.example.com", author="example",
            author_url="https://github.com/example", related_url=related,
        ),
    )


def test_normalization_preserves_independent_sources_and_historical_ids(tmp_path: Path) -> None:
    github = record()
    hackernews = record(
        Source.HACKERNEWS, "70", "https://news.ycombinator.com/item?id=70", "Show HN: A lab calendar",
        "A shared system for reserving study rooms and labs with availability checks online.",
        "https://github.com/Example/calendar/releases/latest",
    )
    repeated_url = record(identity="79", url="https://www.github.com/EXAMPLE/calendar.git")
    invalid = github.model_copy(update={"content_hash": "wrong"})
    directory = record(identity="80", title="example/awesome-calendars",
                       url="https://github.com/example/awesome-calendars")
    path = tmp_path / "records.jsonl"
    path.write_text("bad json\n" + "\n".join(
        item.model_dump_json() for item in (github, hackernews, repeated_url, github, invalid, directory)
    ), encoding="utf-8")
    snapshot, report = normalize([path])
    assert report["invalid_records"] == 2
    assert report["provider_id_duplicates"] == 1
    assert report["canonical_url_duplicates"] == 1
    assert report["cross_source_product_duplicates"] == 1
    assert report["cards_with_multiple_sources"] == 1
    assert len(snapshot.groups) == 1
    group = snapshot.groups[0]
    assert {item.card_id for item in group.sources} == {
        github.card_id, hackernews.card_id, repeated_url.card_id,
    }
    assert {item.as_evidence().evidence_id for item in group.first_citations} == {
        f"{item.card_id}#c0" for item in group.sources
    }
    assert group.sources[0].provenance.author == "example"
    assert group.card.funding_usd is None
    assert group.card.published_at is None and group.card.customer == "unknown"
    assert snapshot.excluded[0].reason == "directory_or_link_collection"


def test_chunk_overlap_and_content_addressed_ids() -> None:
    source = record(summary=" ".join(f"word{index}" for index in range(230)))
    chunks = chunk_record(source)
    assert len(chunks) == 3 and len({item.evidence_id for item in chunks}) == 3
    assert all(item.evidence_id.startswith(f"{source.card_id}#c") for item in chunks)
    assert [item.text.splitlines()[-1].split()[0] for item in chunks] == ["word0", "word96", "word192"]
    assert chunk_record(source.model_copy(update={"fetched_at": datetime.now(timezone.utc)})) == chunks
