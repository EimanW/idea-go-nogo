"""PostgreSQL lexical and vector candidates with reciprocal rank fusion and reranking."""

import re
from collections import defaultdict
from datetime import datetime
from dataclasses import dataclass
from typing import Any

from psycopg.sql import SQL, Composable

from schemas.models import EvidenceItem

from .contracts import Filters, SearchRequest
from .db import vector_literal
from .model import MODEL_KEY, Embedder

from psycopg import Connection
from psycopg.rows import DictRow

WORD = re.compile(r"[^\W_]+")
CANDIDATES = 120
FUSION_WINDOW = 40
RRF_OFFSET = 30
MIN_COSINE = 0.18
WEIGHTS = (0.30, 0.60, 0.10)
BRANCH_WEIGHTS = (0.26, 0.74)
RETRIEVAL_CONFIG = {
    "fts": "english, OR terms, ts_rank_cd normalization 32", "candidates": CANDIDATES,
    "fusion_window": FUSION_WINDOW, "rrf_offset": RRF_OFFSET, "minimum_cosine": MIN_COSINE,
    "fusion_branch_weights": {"lexical": BRANCH_WEIGHTS[0], "vector": BRANCH_WEIGHTS[1]},
    "reranking_weights": {"rrf": WEIGHTS[0], "cosine": WEIGHTS[1], "token_overlap": WEIGHTS[2]},
    "vector_index": "hnsw cosine, ef_search=160, exact with filters",
}


def filter_sql(filters: Filters) -> tuple[Composable, list[Any]]:
    clauses: list[Composable] = []
    args: list[Any] = []
    if filters.sources:
        clauses.append(SQL("s.source = ANY(%s)"))
        args.append([source.value for source in filters.sources])
    if filters.niches:
        clauses.append(SQL("c.tags && %s::text[]"))
        args.append([niche.casefold() for niche in filters.niches])
    for operator, date in ((">=", filters.published_after), ("<", filters.published_before)):
        if date is not None:
            clauses.append(SQL("s.published_at {} %s").format(SQL(operator)))
            args.append(date)
    return SQL(" AND ").join(clauses) if clauses else SQL("TRUE"), args


@dataclass(frozen=True)
class Candidate:
    card_id: str
    evidence_id: str
    text: str
    source: str
    url: str
    retrieved_at: datetime
    semantic: float

    @classmethod
    def from_row(cls, row: DictRow) -> "Candidate":
        return cls(row["card_id"], row["evidence_id"], row["text"], row["source"], row["url"],
                   row["retrieved_at"], float(row["semantic"]))

    def evidence(self) -> EvidenceItem:
        return EvidenceItem(
            card_id=self.card_id, evidence_id=self.evidence_id, quote=self.text[:800],
            source=self.source, url=self.url, retrieved_at=self.retrieved_at,
        )


JOIN = SQL("""
    FROM kb.chunks ch
    JOIN kb.sources s ON s.provider_id = ch.provider_id
    JOIN kb.cards c ON c.id = s.card_id
""")
FIELDS = SQL("s.card_id, ch.evidence_id, ch.text, s.source, ch.citation_url AS url, ch.retrieved_at")


def lexical(
    db: Connection[DictRow], filters: Filters, ts_query: str, vector: str | None,
) -> list[Candidate]:
    condition, args = filter_sql(filters)
    rows = db.execute(SQL("""
        WITH q AS (SELECT to_tsquery('english', %s) AS terms, %s::vector AS embedding)
        SELECT {fields}, coalesce(1 - (ch.embedding <=> q.embedding), 0) AS semantic
        {join} CROSS JOIN q
        WHERE ch.active AND ch.model_key = %s AND ch.document @@ q.terms AND {condition}
        ORDER BY ts_rank_cd(ch.document, q.terms, 32) DESC, ch.evidence_id
        LIMIT %s
    """).format(fields=FIELDS, join=JOIN, condition=condition),
        [ts_query, vector, MODEL_KEY, *args, CANDIDATES]).fetchall()
    return [Candidate.from_row(row) for row in rows]


def semantic(db: Connection[DictRow], filters: Filters, vector: str) -> list[Candidate]:
    condition, args = filter_sql(filters)
    if args:
        # Materialize the eligible set to give rare source/date/niche slices exact recall.
        nearest = SQL("""
            WITH eligible AS MATERIALIZED (
                SELECT {fields}, ch.embedding {join}
                WHERE ch.active AND ch.model_key = %s AND {condition}
            )
            SELECT card_id, evidence_id, text, source, url, retrieved_at,
                   1 - (embedding <=> %s::vector) AS semantic
            FROM eligible ORDER BY semantic DESC, evidence_id LIMIT %s
        """).format(fields=FIELDS, join=JOIN, condition=condition)
        rows = db.execute(nearest, [MODEL_KEY, *args, vector, CANDIDATES]).fetchall()
    else:
        with db.transaction():
            db.execute("SET LOCAL hnsw.ef_search = 160")
            db.execute("SET LOCAL hnsw.iterative_scan = 'strict_order'")
            rows = db.execute(SQL("""
                WITH nearest AS MATERIALIZED (
                    SELECT evidence_id, embedding <=> %s::vector AS distance FROM kb.chunks
                    WHERE active AND model_key = %s ORDER BY distance
                    FETCH FIRST %s ROWS WITH TIES
                )
                SELECT {fields}, 1 - nearest.distance AS semantic
                {join} JOIN nearest USING (evidence_id)
                ORDER BY nearest.distance, ch.evidence_id LIMIT %s
            """).format(fields=FIELDS, join=JOIN),
                (vector, MODEL_KEY, CANDIDATES, CANDIDATES)).fetchall()
    return [Candidate.from_row(row) for row in rows if row["semantic"] >= MIN_COSINE]


def by_card(candidates: list[Candidate]) -> list[Candidate]:
    unique: dict[str, Candidate] = {}
    for candidate in candidates:
        unique.setdefault(candidate.card_id, candidate)
    return list(unique.values())[:FUSION_WINDOW]


def rerank(
    words: set[str], lexical_candidates: list[Candidate], vector_candidates: list[Candidate],
) -> list[Candidate]:
    fused: dict[str, float] = defaultdict(float)
    matches: dict[str, dict[str, Candidate]] = defaultdict(dict)
    for branch, weight in zip((lexical_candidates, vector_candidates), BRANCH_WEIGHTS, strict=True):
        for rank, candidate in enumerate(branch, 1):
            fused[candidate.card_id] += weight / (RRF_OFFSET + rank)
            matches[candidate.card_id][candidate.evidence_id] = candidate

    def relevance(candidate: Candidate) -> float:
        text = set(WORD.findall(candidate.text.casefold()))
        overlap = len(words & text) / max(1, len(words))
        return WEIGHTS[1] * max(0.0, candidate.semantic) + WEIGHTS[2] * overlap

    best = [
        min(candidates.values(), key=lambda candidate: (-relevance(candidate), candidate.evidence_id))
        for candidates in matches.values()
    ]
    return sorted(best, key=lambda candidate: (
        -(WEIGHTS[0] * fused[candidate.card_id] * (RRF_OFFSET + 1) + relevance(candidate)),
        candidate.card_id, candidate.evidence_id,
    ))


def search(
    db: Connection[DictRow], model: Embedder | None, request: SearchRequest,
) -> list[EvidenceItem]:
    terms = list(dict.fromkeys(WORD.findall(request.query.casefold())))[:40]
    vector = None
    if request.mode != "lexical":
        if model is None:
            raise RuntimeError("embedding model is unavailable")
        vector = vector_literal(model.encode([request.query])[0])
    keywords = by_card(lexical(db, request, " | ".join(terms), vector)) \
        if request.mode != "vector" else []
    neighbors = by_card(semantic(db, request, vector)) if vector is not None else []
    if request.mode == "lexical":
        ranked = keywords
    elif request.mode == "vector":
        ranked = neighbors
    else:
        ranked = rerank(set(terms), keywords, neighbors)
    return [candidate.evidence() for candidate in ranked[:request.k]]
