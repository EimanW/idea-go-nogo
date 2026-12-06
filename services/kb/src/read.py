"""Read-only data access for card resolution and analyst coverage."""

from collections import defaultdict
from typing import Any

from psycopg import Connection
from psycopg.rows import DictRow
from psycopg.sql import SQL

from schemas.models import EvidenceItem, IdeaCard

from .contracts import CardDetails, CardPage, CardQuery, Coverage, EvidenceDetails, SourceReference
from .model import MODEL_KEY
from .retrieval import filter_sql

SOURCES = """
    SELECT card_id, provider_id, source, source_id, url, published_at, fetched_at,
           record->'tags' AS tags, record->'provenance'->>'author' AS author,
           record->'provenance'->>'author_url' AS author_url,
           record->'provenance'->>'license_name' AS license_name,
           record->'provenance'->>'related_url' AS related_url
    FROM kb.sources WHERE card_id = ANY(%s) ORDER BY card_id, source, provider_id
"""


def with_sources(db: Connection[DictRow], rows: list[DictRow]) -> list[CardDetails]:
    grouped: dict[str, list[SourceReference]] = defaultdict(list)
    for row in db.execute(SOURCES, ([row["id"] for row in rows],)).fetchall():
        card_id = row.pop("card_id")
        grouped[card_id].append(SourceReference.model_validate(row))
    return [
        CardDetails(card=IdeaCard.model_validate(row["card"]), sources=grouped[row["id"]])
        for row in rows
    ]


def card(db: Connection[DictRow], card_id: str) -> CardDetails | None:
    rows = db.execute("""
        SELECT c.id, c.card FROM kb.card_aliases a JOIN kb.cards c ON a.card_id = c.id
        WHERE a.alias = %s
    """, (card_id,)).fetchall()
    return with_sources(db, rows)[0] if rows else None


def cards(db: Connection[DictRow], query: CardQuery) -> CardPage:
    condition, args = filter_sql(query)
    rows = db.execute(SQL("""
        SELECT c.id, c.card FROM kb.cards c
        WHERE c.id > %s AND EXISTS (
            SELECT 1 FROM kb.sources s WHERE s.card_id = c.id AND {condition}
        )
        ORDER BY c.id LIMIT %s
    """).format(condition=condition), [query.after or "", *args, query.limit + 1]).fetchall()
    page = rows[:query.limit]
    return CardPage(
        items=with_sources(db, page),
        next_after=page[-1]["id"] if len(rows) > query.limit else None,
    )


def evidence(db: Connection[DictRow], evidence_id: str) -> EvidenceDetails | None:
    if evidence_id.endswith("#c0"):
        row = db.execute("""
            SELECT e.evidence, s.card_id, e.exclusion FROM kb.citations e
            LEFT JOIN kb.sources s ON s.provider_id = e.provider_id WHERE e.evidence_id = %s
        """, (evidence_id,)).fetchone()
        if not row:
            return None
        return EvidenceDetails(
            evidence=EvidenceItem.model_validate(row["evidence"]), resolved_card_id=row["card_id"],
            active=row["card_id"] is not None,
            exclusion=row["exclusion"] if row["card_id"] is None else None,
        )
    row = db.execute("""
        SELECT ch.evidence_id, s.card_id, left(ch.text, 800) AS quote, s.source, ch.citation_url AS url,
               ch.retrieved_at, ch.active FROM kb.chunks ch
        JOIN kb.sources s ON s.provider_id = ch.provider_id WHERE ch.evidence_id = %s
    """, (evidence_id,)).fetchone()
    if not row:
        return None
    active = row.pop("active")
    return EvidenceDetails(
        evidence=EvidenceItem.model_validate(row), resolved_card_id=row["card_id"], active=active,
    )


def coverage(db: Connection[DictRow], stale_after_days: int) -> Coverage:
    with db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        combined: dict[str, Any] = db.execute("""
            SELECT (SELECT count(*) FROM kb.cards) AS cards,
                   (SELECT count(*) FROM kb.chunks WHERE active AND model_key = %s) AS active_chunks,
                   coalesce(sum(new_cards), 0) AS new_cards,
                   coalesce(sum(updated_cards), 0) AS updated_cards
            FROM kb.ingestion_runs
        """, (MODEL_KEY,)).fetchone() or {}
        sources = db.execute("""
            SELECT source, count(DISTINCT card_id) AS cards, count(*) AS records,
                   max(published_at) AS latest_published_at, max(fetched_at) AS latest_fetched_at,
                   count(*) FILTER (WHERE fetched_at < now() - make_interval(days => %s)) AS stale_records
            FROM kb.sources GROUP BY source ORDER BY source
        """, (stale_after_days,)).fetchall()
        tags = db.execute("""
            SELECT tag, count(*) AS cards FROM kb.cards, unnest(tags) AS tag GROUP BY tag ORDER BY tag
        """).fetchall()
        runs = db.execute("SELECT status, count(*) AS count FROM kb.ingestion_runs GROUP BY status").fetchall()
    return Coverage.model_validate({
        **combined, "sources": sources, "niches": {row["tag"]: row["cards"] for row in tags},
        "ingestion_runs": {row["status"]: row["count"] for row in runs},
        "stale_after_days": stale_after_days, "model_key": MODEL_KEY,
    })
