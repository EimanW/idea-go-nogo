import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from jobs.ingestion.normalize import Group, Snapshot, VERSION, as_card, product_keys
from jobs.ingestion.store import ingest
from schemas.acquisition import Source

from services.kb.src import read
from services.kb.src.contracts import SearchRequest
from services.kb.src.db import connect, migrate
from services.kb.src.main import app
from services.kb.src.model import DIMENSIONS, MiniLM, model_directory
from services.kb.src.retrieval import search

from .test_normalize import record

pytestmark = pytest.mark.skipif(not os.environ.get("KB_TEST_DATABASE_URL"), reason="requires real PostgreSQL/pgvector")


class FailSecondBatch:
    def __init__(self, real: MiniLM) -> None:
        self.real = real
        self.calls = 0

    def encode(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        if self.calls > 1:
            raise RuntimeError("simulated interrupted embedding batch")
        return self.real.encode(texts)


def group(*records):
    return Group(
        card=as_card(list(records)), sources=list(records), first_citations=list(records),
        identities=sorted(set().union(*(product_keys(item) for item in records))),
    )


def test_real_db_recovery_idempotency_search_and_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    dsn = os.environ["KB_TEST_DATABASE_URL"]
    monkeypatch.setenv("KB_DATABASE_URL", dsn)
    first = record()
    same_product = record(
        Source.HACKERNEWS, "71", "https://news.ycombinator.com/item?id=71",
        "Show HN: Shared lab calendar", "Reserve study rooms with an online calendar.",
        first.canonical_url,
    ).model_copy(update={"published_at": datetime(2026, 1, 1, tzinfo=timezone.utc)})
    second = record(identity="72", url="https://github.com/example/expense-tracker",
                    title="example/expense-tracker",
                    summary="Personal finance dashboard to track monthly income and expenses.")
    groups = [group(first, same_product), group(second)]
    snapshot = Snapshot(version=VERSION, groups=groups, excluded=[])
    checksum = hashlib.sha256(snapshot.model_dump_json().encode()).hexdigest()
    model = MiniLM(model_directory())
    with connect(dsn) as db:
        with db.transaction(force_rollback=True):
            migrate(db)
            migrate(db)
            failed = FailSecondBatch(model)
            with pytest.raises(RuntimeError, match="simulated"):
                ingest(db, snapshot, checksum, failed, group_batch=1)
            checkpoint = db.execute("""
                SELECT id, completed_groups, status FROM kb.ingestion_runs
                ORDER BY started_at DESC LIMIT 1
            """).fetchone()
            assert checkpoint and checkpoint["completed_groups"] == 1 and checkpoint["status"] == "failed"
            resumed = ingest(db, snapshot, checksum, model, group_batch=1)
            assert resumed["resumed_from"] == checkpoint["id"]
            assert resumed["persisted_cards"] == 2 and resumed["persisted_sources"] == 3
            replay = ingest(db, snapshot, checksum, model, group_batch=1)
            assert replay["new_cards"] == replay["new_embeddings"] == replay["updated_cards"] == 0
            assert replay["cached_embeddings"] == replay["active_chunks"] == 3
            index = db.execute("""
                SELECT indexdef FROM pg_indexes WHERE schemaname = 'kb' AND indexname = 'kb_chunk_vector'
            """).fetchone()
            assert index and "USING hnsw" in index["indexdef"]
            vector = db.execute("""
                SELECT vector_dims(embedding) AS dimensions, vector_norm(embedding) AS norm FROM kb.chunks
                LIMIT 1
            """).fetchone()
            assert vector and vector["dimensions"] == DIMENSIONS and vector["norm"] == pytest.approx(1)
            resolved = read.evidence(db, same_product.as_evidence().evidence_id)
            assert resolved and resolved.resolved_card_id == groups[0].card.id
            assert resolved.evidence == same_product.as_evidence()
            assert read.card(db, first.card_id).card.id == groups[0].card.id
            for mode in ("lexical", "vector", "hybrid"):
                request = SearchRequest.model_validate({
                    "query": "reserve study rooms", "k": 5, "mode": mode,
                    "sources": ["hackernews"], "niches": ["calendar"],
                    "published_after": "2026-01-01T00:00:00Z", "published_before": "2026-01-02T00:00:00Z",
                })
                result = search(db, model, request)
                assert len(result) == 1 and result[0].url == same_product.canonical_url
                assert search(db, model, request) == result
                assert read.evidence(db, result[0].evidence_id).evidence == result[0]
                empty = request.model_copy(update={"niches": ["missing"]})
                assert search(db, model, empty) == []
            with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
                db.execute("UPDATE kb.sources SET source = 'invalid' WHERE source = 'github'")
            with pytest.raises(psycopg.errors.UniqueViolation), db.transaction():
                db.execute("INSERT INTO kb.sources SELECT * FROM kb.sources LIMIT 1")
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 503
        assert client.post("/search", json={"query": "hello", "k": 100}).status_code == 422
        assert client.post("/search", json={"query": "***"}).status_code == 422
        assert client.post("/search", json={"query": "x", "sources": ["private"]}).status_code == 422


def test_unavailable_model_has_live_health(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("KB_MODEL_DIR", str(tmp_path / "absent"))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 503
