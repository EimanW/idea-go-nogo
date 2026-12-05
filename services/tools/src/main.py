"""Internal API for bounded searches of approved public providers."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from schemas.acquisition import SearchRequest, SearchResponse

from .service import ToolService


def create_app(service: ToolService | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if service is not None:
            app.state.tools = service
            yield
        else:
            async with ToolService.runtime() as runtime:
                app.state.tools = runtime
                yield

    app = FastAPI(title="M5 Controlled Tools", lifespan=lifespan)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    async def ready(request: Request, response: Response) -> dict[str, str]:
        tools: ToolService = request.app.state.tools
        if not await tools.cache.ready():
            response.status_code = 503
            return {"status": "unavailable"}
        return {"status": "ready"}

    @app.post("/fetch")
    @app.post("/search")
    async def fetch(body: SearchRequest, request: Request) -> SearchResponse:
        tools: ToolService = request.app.state.tools
        return await tools.search(body)

    return app


app = create_app()
