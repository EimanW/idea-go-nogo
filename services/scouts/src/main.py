"""M4 internal service. Scheduled collection uses the same M5 client."""

import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response

from schemas.acquisition import ScoutRequest, ScoutResponse

from .client import BUDGET_HEADERS, ToolClient, internal_client, tools_url
from .scout import ScoutService


def create_app(tools: ToolClient | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        if tools is not None:
            app.state.tools = tools
            app.state.scouts = ScoutService(tools)
            yield
        else:
            async with internal_client(tools_url()) as client:
                app.state.tools = ToolClient(client)
                app.state.scouts = ScoutService(app.state.tools)
                yield

    app = FastAPI(title="M4 Scouts", lifespan=lifespan)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    async def ready(request: Request, response: Response) -> dict[str, str]:
        client: ToolClient = request.app.state.tools
        if not await client.ready():
            response.status_code = 503
            return {"status": "unavailable"}
        return {"status": "ready"}

    @app.post("/scout")
    async def scout(body: ScoutRequest, request: Request) -> ScoutResponse:
        scouts: ScoutService = request.app.state.scouts
        pages = request.headers.get("X-Page-Budget", "6")
        if not re.fullmatch(r"[0-9]{1,3}", pages):
            raise HTTPException(422, "Invalid page budget")
        headers = {}
        for name in ("X-Run-Id", "X-Page-Budget", "X-Token-Budget", "X-Cost-Budget-Usd"):
            value = request.headers.get(name)
            if value is not None and re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}", value):
                headers[name] = value
        context = BUDGET_HEADERS.set(headers)
        try:
            return await scouts.acquire(body, page_limit=min(6, int(pages)))
        finally:
            BUDGET_HEADERS.reset(context)

    return app


app = create_app()
