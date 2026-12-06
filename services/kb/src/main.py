"""Independent M6 knowledge base HTTP service."""

import logging
import os
from contextlib import asynccontextmanager
from typing import Annotated, AsyncIterator

import psycopg
from fastapi import FastAPI, HTTPException, Query, Request

from . import read, retrieval
from .contracts import (
    CardDetails, CardID, CardPage, CardQuery, Coverage, EvidenceDetails, EvidenceID,
    SearchRequest, SearchResponse,
)
from .db import connect
from .model import MODEL_KEY, MiniLM, model_directory

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    try:
        app.state.model = MiniLM(model_directory())
    except Exception as error:
        logger.error("Offline embedding model unavailable (%s)", type(error).__name__)
        app.state.model = None
    yield


app = FastAPI(title="Idea Knowledge Base", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready(request: Request) -> dict[str, str]:
    if request.app.state.model is None:
        raise HTTPException(503, "Offline embedding model unavailable")
    try:
        with connect() as db:
            row = db.execute("""
                SELECT EXISTS (
                    SELECT 1 FROM kb.chunks WHERE active AND model_key = %s
                ) AS indexed
            """, (MODEL_KEY,)).fetchone()
    except (psycopg.Error, RuntimeError) as error:
        raise HTTPException(503, "KB database or schema unavailable") from error
    if not row or not row["indexed"]:
        raise HTTPException(503, "Corpus is not indexed for this model")
    return {"status": "ready"}


@app.post("/search")
def search(body: SearchRequest, request: Request) -> SearchResponse:
    if body.mode != "lexical" and request.app.state.model is None:
        raise HTTPException(503, "Offline embedding model unavailable")
    try:
        with connect() as db, db.transaction():
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            return SearchResponse(evidence=retrieval.search(db, request.app.state.model, body))
    except (psycopg.Error, RuntimeError) as error:
        raise HTTPException(503, "KB retrieval unavailable") from error


@app.get("/cards")
def list_cards(query: Annotated[CardQuery, Query()]) -> CardPage:
    with connect() as db:
        return read.cards(db, query)


@app.get("/cards/{card_id}")
def resolve_card(card_id: CardID) -> CardDetails:
    with connect() as db:
        item = read.card(db, card_id)
    if item is None:
        raise HTTPException(404, "Card not found")
    return item


@app.get("/evidence/{evidence_id}")
def resolve_evidence(evidence_id: EvidenceID) -> EvidenceDetails:
    with connect() as db:
        item = read.evidence(db, evidence_id)
    if item is None:
        raise HTTPException(404, "Evidence not found")
    return item


@app.get("/coverage")
def coverage() -> Coverage:
    with connect() as db:
        return read.coverage(db, int(os.environ.get("KB_STALE_AFTER_DAYS", "30")))
