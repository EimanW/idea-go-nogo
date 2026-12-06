"""Evaluate ranked M6 evidence on a versioned corpus and identified qrels."""

import argparse
import hashlib
import json
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from jobs.ingestion.normalize import Snapshot
from services.kb.src.contracts import CardID, Filters, SearchRequest
from services.kb.src.db import connect
from services.kb.src.model import MODEL_KEY, MODEL_REVISION, MiniLM, model_directory
from services.kb.src.retrieval import RETRIEVAL_CONFIG, search

MODES = ("lexical", "vector", "hybrid")
MIN_QUERIES = 20
THRESHOLDS = {"recall_at_5": 0.60, "mrr": 0.50}


class Judgment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    query: str
    filters: Filters = Field(default_factory=Filters)
    relevant: list[CardID] = Field(min_length=1)
    author: str | None = None
    reviewer: str | None = None

    @model_validator(mode="after")
    def valid_request(self) -> "Judgment":
        SearchRequest(query=self.query, **self.filters.model_dump())
        if len(set(self.relevant)) != len(self.relevant):
            raise ValueError("duplicate card IDs in relevance judgment")
        return self


class QuerySet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["provisional", "human-reviewed"]
    corpus_sha256: str
    queries: list[Judgment] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_review(self) -> "QuerySet":
        if len({row.id for row in self.queries}) != len(self.queries):
            raise ValueError("duplicate query IDs")
        if len({row.query.strip().casefold() for row in self.queries}) != len(self.queries):
            raise ValueError("duplicate query texts")
        if self.status == "human-reviewed":
            if len(self.queries) < MIN_QUERIES:
                raise ValueError("at least 20 human-written queries are required")
            if any(not (row.author and row.author.strip() and row.reviewer and row.reviewer.strip())
                   for row in self.queries):
                raise ValueError("human author and judgment reviewer are required")
        return self


def score(ranked: list[str], relevant: set[str]) -> dict[str, float]:
    unique = list(dict.fromkeys(ranked))[:5]
    hits = [rank for rank, item in enumerate(unique, 1) if item in relevant]
    return {
        "recall_at_5": len(hits) / len(relevant) if relevant else 0.0,
        "mrr": 1 / hits[0] if hits else 0.0,
    }


def passes(metrics: dict[str, float]) -> bool:
    return all(metrics.get(name, 0.0) >= threshold for name, threshold in THRESHOLDS.items())


def evaluate(corpus: Path, query_file: Path) -> dict[str, object]:
    started = time.perf_counter()
    corpus_data = corpus.read_bytes()
    corpus_id = hashlib.sha256(corpus_data).hexdigest()
    query_data = query_file.read_bytes()
    query_set = QuerySet.model_validate_json(query_data.decode("utf-8-sig"))
    if query_set.corpus_sha256 != corpus_id:
        raise ValueError("query set pin does not match the snapshot checksum")
    snapshot = Snapshot.model_validate_json(corpus_data)
    card_ids = {group.card.id for group in snapshot.groups}
    queries = query_set.queries
    unknown = {card for row in queries for card in row.relevant} - card_ids
    if unknown:
        raise ValueError(f"relevance judgments reference unknown cards: {sorted(unknown)}")
    model = MiniLM(model_directory())
    configurations: dict[str, object] = {}
    with connect() as db:
        indexed = {
            row["id"] for row in db.execute("""
                SELECT DISTINCT s.card_id AS id FROM kb.sources s
                JOIN kb.chunks ch ON s.provider_id = ch.provider_id
                WHERE ch.active AND ch.model_key = %s
            """, (MODEL_KEY,)).fetchall()
        }
        applied = db.execute("""
            SELECT snapshot_sha256, status, model_key FROM kb.ingestion_runs
            ORDER BY started_at DESC LIMIT 1
        """).fetchone()
        if (
            indexed != card_ids or not applied or applied["status"] != "passed"
            or applied["snapshot_sha256"] != corpus_id or applied["model_key"] != MODEL_KEY
        ):
            raise ValueError("database must contain the completed pinned evaluation corpus only")
        for mode in MODES:
            mode_started = time.perf_counter()
            details = []
            scores: list[dict[str, float]] = []
            for row in queries:
                request = SearchRequest.model_validate({
                    "query": row.query, "mode": mode, "k": 5, **row.filters.model_dump(),
                })
                evidence = search(db, model, request)
                ranked = [item.card_id for item in evidence]
                relevant = set(row.relevant)
                scores.append(score(ranked, relevant))
                details.append({
                    "id": row.id, "query": row.query, "ranked_card_ids": ranked,
                    "ranked_evidence_ids": [item.evidence_id for item in evidence],
                    "relevant_card_ids": sorted(relevant), "missed_card_ids": sorted(relevant - set(ranked)),
                    **scores[-1],
                })
            metrics = {
                name: sum(scored[name] for scored in scores) / len(scores) for name in THRESHOLDS
            }
            configurations[mode] = {
                "metrics": metrics, "meets_threshold": passes(metrics), "per_query": details,
                "elapsed_seconds": round(time.perf_counter() - mode_started, 3),
            }
    return {
        "corpus_sha256": corpus_id, "corpus_cards": len(card_ids),
        "query_set_sha256": hashlib.sha256(query_data).hexdigest(), "query_status": query_set.status,
        "query_count": len(queries), "model_key": MODEL_KEY, "model_revision": MODEL_REVISION,
        "retrieval_config": RETRIEVAL_CONFIG, "thresholds": THRESHOLDS,
        "elapsed_seconds": round(time.perf_counter() - started, 3), "configurations": configurations,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args()
    if args.gate and not args.queries.is_file():
        parser.exit(2, "Retrieval quality pending: human-authored, reviewed qrels are missing.\n")
    result = evaluate(args.snapshot, args.queries)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    query_status = result["query_status"]
    configurations = result["configurations"]
    assert isinstance(configurations, dict)
    print(f"{query_status} evaluation on {result['corpus_cards']} cards and {result['query_count']} queries")
    for label, outcome in configurations.items():
        print(f"{label}: {outcome['metrics']}")
    if args.gate:
        if query_status != "human-reviewed":
            parser.exit(2, "Retrieval quality pending: provisional qrels cannot satisfy the gate.\n")
        if not configurations["hybrid"]["meets_threshold"]:
            parser.exit(1, "Hybrid retrieval fell below the frozen thresholds.\n")


if __name__ == "__main__":
    main()
