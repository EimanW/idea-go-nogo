from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from typing import cast

from fastapi import FastAPI, Request

from .config import VerdictConfig, load_config
from .engine import calculate_verdict
from .models import VerdictRequest, WhatIfRequest
from schemas import Verdict


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.config = load_config()
    yield


app = FastAPI(title="M11 Verdict Engine", lifespan=lifespan)


def _config(request: Request) -> VerdictConfig:
    return cast(VerdictConfig, request.app.state.config)


@app.post("/verdict", response_model=Verdict)
def verdict_endpoint(payload: VerdictRequest, request: Request) -> Verdict:
    return calculate_verdict(payload, _config(request))


@app.post("/whatif", response_model=Verdict)
def whatif_endpoint(payload: WhatIfRequest, request: Request) -> Verdict:
    changed_scores = [
        score.model_copy(update={"score": payload.new_score})
        if score.dimension == payload.dimension
        else score
        for score in payload.scores
    ]
    changed_request = VerdictRequest(
        **payload.model_dump(exclude={"dimension", "new_score", "version", "scores"}),
        version=payload.version + 1,
        scores=changed_scores,
    )
    return calculate_verdict(changed_request, _config(request))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready(request: Request) -> dict[str, str]:
    _config(request)
    return {"status": "ready"}
