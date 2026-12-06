"""M4 internal service. Scheduled collection uses the same M5 client."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from schemas.acquisition import ScoutRequest, ScoutResponse

from .client import ToolClient, internal_client, tools_url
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
        return await scouts.acquire(body)

    return app


app = create_app()
