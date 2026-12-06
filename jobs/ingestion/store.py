"""Persist card groups and their evidence with transactional checkpoints."""

import json
from collections.abc import Callable
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from schemas.acquisition import SourceRecord

from services.kb.src.db import INGESTION_LOCK, vector_literal
from services.kb.src.model import BATCH_SIZE, MODEL_KEY, Embedder

from .chunks import chunk_record
from .normalize import Group, Snapshot, as_card

Database = psycopg.Connection[DictRow]
Progress = Callable[[dict[str, object]], None]


def save_citation(db: Database, record: SourceRecord, reason: str | None = None) -> None:
    evidence = record.as_evidence()
    db.execute("""
        INSERT INTO kb.citations (evidence_id, provider_id, evidence, exclusion)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (evidence_id) DO UPDATE SET exclusion = EXCLUDED.exclusion
        WHERE kb.citations.exclusion IS DISTINCT FROM EXCLUDED.exclusion
    """, (evidence.evidence_id, record.card_id, Jsonb(evidence.model_dump(mode="json")), reason))


def bind_group(db: Database, group: Group) -> tuple[str, bool]:
    aliases = [record.card_id for record in group.sources]
    existing = db.execute("""
        SELECT id FROM kb.cards WHERE id IN (
            SELECT card_id FROM kb.card_aliases WHERE alias = ANY(%s)
            UNION SELECT card_id FROM kb.identities WHERE identity = ANY(%s)
        ) ORDER BY created_at, id
    """, (aliases, group.identities)).fetchall()
    card_id = existing[0]["id"] if existing else group.card.id
    if not existing:
        db.execute("INSERT INTO kb.cards (id, card, tags) VALUES (%s, %s, %s)", (
            card_id, Jsonb(group.card.model_dump(mode="json")), group.card.niche_tags,
        ))
    for row in existing[1:]:
        old_id = row["id"]
        db.execute("UPDATE kb.sources SET card_id = %s WHERE card_id = %s", (card_id, old_id))
        db.execute("UPDATE kb.card_aliases SET card_id = %s WHERE card_id = %s", (card_id, old_id))
        db.execute("UPDATE kb.identities SET card_id = %s WHERE card_id = %s", (card_id, old_id))
        db.execute("DELETE FROM kb.cards WHERE id = %s", (old_id,))
    with db.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO kb.card_aliases (alias, card_id) VALUES (%s, %s)
            ON CONFLICT (alias) DO NOTHING
        """, [(alias, card_id) for alias in aliases])
        cursor.executemany("""
            INSERT INTO kb.identities (identity, card_id) VALUES (%s, %s)
            ON CONFLICT (identity) DO NOTHING
        """, [(identity, card_id) for identity in group.identities])
    return card_id, not existing


def save_source(db: Database, card_id: str, record: SourceRecord) -> bool:
    row = db.execute("""
        INSERT INTO kb.sources
        (provider_id, card_id, source, source_id, url, published_at, fetched_at, record)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (provider_id) DO UPDATE SET
          url = EXCLUDED.url, published_at = EXCLUDED.published_at,
          fetched_at = EXCLUDED.fetched_at, record = EXCLUDED.record
        WHERE (EXCLUDED.fetched_at, EXCLUDED.record->>'content_hash')
              >= (kb.sources.fetched_at, kb.sources.record->>'content_hash')
        RETURNING provider_id
    """, (
        record.card_id, card_id, record.source.value, record.source_id, record.canonical_url,
        record.published_at, record.fetched_at, Jsonb(record.model_dump(mode="json")),
    )).fetchone()
    return row is not None


def save_group(db: Database, group: Group) -> tuple[int, int]:
    card_id, created = bind_group(db, group)
    for historical in group.first_citations:
        save_citation(db, historical)
    for record in group.sources:
        if not save_source(db, card_id, record):
            continue
        chunks = chunk_record(record)
        db.execute("""
            UPDATE kb.chunks SET active = false WHERE provider_id = %s AND active
            AND NOT (evidence_id = ANY(%s))
        """, (record.card_id, [chunk.evidence_id for chunk in chunks]))
        with db.cursor() as cursor:
            cursor.executemany("""
                INSERT INTO kb.chunks
                    (evidence_id, provider_id, model_key, text_hash, text, embedding, retrieved_at, citation_url)
                SELECT %s, %s, model_key, text_hash, %s, embedding, %s, %s
                FROM kb.embedding_cache WHERE model_key = %s AND text_hash = %s
                ON CONFLICT (evidence_id) DO UPDATE SET
                    active = true, model_key = EXCLUDED.model_key, embedding = EXCLUDED.embedding
                WHERE NOT kb.chunks.active OR kb.chunks.model_key <> EXCLUDED.model_key
            """, [
                (chunk.evidence_id, record.card_id, chunk.text, record.fetched_at, record.canonical_url,
                 MODEL_KEY, chunk.text_hash) for chunk in chunks
            ])
    if created:
        return 1, 0
    rows = db.execute("SELECT record FROM kb.sources WHERE card_id = %s", (card_id,)).fetchall()
    stored_sources = [SourceRecord.model_validate(row["record"]) for row in rows]
    card = as_card(stored_sources).model_copy(update={"id": card_id})
    payload = Jsonb(card.model_dump(mode="json"))
    updated = db.execute("""
        UPDATE kb.cards SET card = %s, tags = %s, updated_at = clock_timestamp()
        WHERE id = %s AND card IS DISTINCT FROM %s
    """, (payload, card.niche_tags, card_id, payload))
    return 0, updated.rowcount


def cache_embeddings(db: Database, groups: list[Group], model: Embedder) -> int:
    texts = {
        chunk.text_hash: chunk.text for group in groups
        for source in group.sources for chunk in chunk_record(source)
    }
    existing = {row["text_hash"] for row in db.execute("""
        SELECT text_hash FROM kb.embedding_cache WHERE model_key = %s AND text_hash = ANY(%s)
    """, (MODEL_KEY, list(texts))).fetchall()}
    entries = [(checksum, body) for checksum, body in sorted(texts.items()) if checksum not in existing]
    for offset in range(0, len(entries), BATCH_SIZE):
        batch = entries[offset:offset + BATCH_SIZE]
        encoded = model.encode([text for _, text in batch])
        with db.transaction(), db.cursor() as cursor:
            cursor.executemany("""
                INSERT INTO kb.embedding_cache (model_key, text_hash, embedding)
                VALUES (%s, %s, %s::vector) ON CONFLICT DO NOTHING
            """, [
                (MODEL_KEY, checksum, vector_literal(vector))
                for (checksum, _), vector in zip(batch, encoded, strict=True)
            ])
    return len(entries)


def emit(data: dict[str, object]) -> None:
    print(json.dumps(data, default=str, sort_keys=True), flush=True)


def ingest(
    db: Database, snapshot: Snapshot, checksum: str, model: Embedder, *,
    group_batch: int = 32, progress: Progress = emit,
) -> dict[str, object]:
    if group_batch < 1:
        raise ValueError("group_batch must be positive")
    acquired = db.execute("SELECT pg_try_advisory_lock(%s) AS acquired", (INGESTION_LOCK,)).fetchone()
    if not acquired or not acquired["acquired"]:
        raise RuntimeError("another KB ingestion is running")
    run_id = uuid4()
    try:
        return run_ingestion(db, snapshot, checksum, model, run_id, group_batch, progress)
    finally:
        db.execute("SELECT pg_advisory_unlock(%s)", (INGESTION_LOCK,))


def run_ingestion(
    db: Database, snapshot: Snapshot, checksum: str, model: Embedder, run_id: UUID,
    group_batch: int, progress: Progress,
) -> dict[str, object]:
    latest = db.execute("""
        SELECT id, snapshot_sha256, model_key, status, completed_groups FROM kb.ingestion_runs
        ORDER BY started_at DESC LIMIT 1
    """).fetchone()
    db.execute("""
        UPDATE kb.ingestion_runs SET status = 'interrupted', completed_at = clock_timestamp(),
               error = 'previous writer lost its session'
        WHERE status = 'running'
    """)
    resume = (
        latest if latest and latest["status"] in {"failed", "running", "interrupted"}
        and latest["snapshot_sha256"] == checksum and latest["model_key"] == MODEL_KEY else None
    )
    offset = resume["completed_groups"] if resume else 0
    total = len(snapshot.groups)
    db.execute("""
        INSERT INTO kb.ingestion_runs
          (id, snapshot_sha256, model_key, status, resumed_from, completed_groups, total_groups)
        VALUES (%s, %s, %s, 'running', %s, %s, %s)
    """, (run_id, checksum, MODEL_KEY, resume["id"] if resume else None, offset, total))
    state: dict[str, object] = {
        "id": run_id, "snapshot_sha256": checksum, "model_key": MODEL_KEY,
        "resumed_from": resume["id"] if resume else None, "completed_groups": offset,
        "total_groups": total, "remaining_groups": total - offset, "batches": 0,
        "status": "running",
    }
    created = updated = embedded = batches = 0
    try:
        progress(state.copy())
        with db.transaction():
            for excluded in snapshot.excluded:
                save_citation(db, excluded.record, excluded.reason)
        for start in range(offset, total, group_batch):
            groups = snapshot.groups[start:start + group_batch]
            embedded += cache_embeddings(db, groups, model)
            with db.transaction():
                for group in groups:
                    added, changed = save_group(db, group)
                    created += added
                    updated += changed
                batches += 1
                finished = start + len(groups)
                db.execute("""
                    UPDATE kb.ingestion_runs SET completed_groups = %s, batches = %s,
                        new_cards = %s, updated_cards = %s, new_embeddings = %s WHERE id = %s
                """, (finished, batches, created, updated, embedded, run_id))
            state.update(completed_groups=finished, remaining_groups=total - finished, batches=batches,
                         new_cards=created, updated_cards=updated, new_embeddings=embedded)
            progress(state.copy())
        for table in ("cards", "sources", "chunks"):
            db.execute(psycopg.sql.SQL("ANALYZE kb.{}").format(psycopg.sql.Identifier(table)))
        db.execute("""
            UPDATE kb.ingestion_runs SET status = 'passed', completed_at = clock_timestamp()
            WHERE id = %s
        """, (run_id,))
    except BaseException as error:
        # Do not persist user-supplied text or connection strings from exception parameters.
        reason = type(error).__name__
        db.execute("""
            UPDATE kb.ingestion_runs SET status = 'failed', completed_at = clock_timestamp(),
                   error = %s WHERE id = %s
        """, (reason, run_id))
        state.update(status="failed", error=reason)
        progress(state.copy())
        raise
    state["status"] = "passed"
    counts = db.execute("""
        SELECT (SELECT count(*) FROM kb.cards) AS persisted_cards,
               (SELECT count(*) FROM kb.sources) AS persisted_sources,
               (SELECT count(*) FROM kb.chunks WHERE active) AS active_chunks,
               (SELECT count(*) FROM kb.embedding_cache WHERE model_key = %s) AS cached_embeddings
    """, (MODEL_KEY,)).fetchone()
    state.update(counts or {})
    progress(state.copy())
    return state
