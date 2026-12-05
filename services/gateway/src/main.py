from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import os
from typing import Callable

from fastapi import FastAPI, Request, Response
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address
from slowapi.extension import _rate_limit_exceeded_handler
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .auth import AuthenticationService
from .downstream import DownstreamClient, FakeOrchestratorClient, HttpOrchestratorClient
from .middleware import BodySizeLimitMiddleware, MetricsMiddleware
from .repositories import (
    DatabaseRepository,
    RedisCacheRepository,
    SQLAlchemyGatewayRepository,
)
from .repositories.gateway import GatewayRepository
from .repositories.interfaces import CacheRepository
from .routes.auth import build_auth_router
from .routes.health import router as health_router
from .routes.ideas import build_ideas_router
from .routes.profile import build_profile_router
from .routes.runs import build_runs_router
from .services import ProfileService, ReadinessService, VerdictCacheService
from .services.gateway import GatewayService
from .settings import Settings


class DynamicCORSMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        origin = headers.get(b"origin", b"").decode("latin-1")
        allowed_origin = scope["app"].state.settings.ui_origin
        allowed = origin == allowed_origin
        if scope.get("method") == "OPTIONS" and b"access-control-request-method" in headers:
            if not allowed:
                response = Response(status_code=400)
                await response(scope, receive, send)
                return
            response = Response(status_code=204)
            response.headers["Access-Control-Allow-Origin"] = allowed_origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
            response.headers["Vary"] = "Origin"
            await response(scope, receive, send)
            return

        async def cors_send(message: Message) -> None:
            if message["type"] == "http.response.start" and allowed:
                response_headers = list(message.get("headers", []))
                response_headers.extend(
                    [
                        (b"access-control-allow-origin", allowed_origin.encode("latin-1")),
                        (b"access-control-allow-credentials", b"true"),
                        (b"vary", b"Origin"),
                    ]
                )
                message["headers"] = response_headers
            await send(message)

        await self.app(scope, receive, cors_send)


def rate_limit_key(request: object) -> str:
    from fastapi import Request

    if not isinstance(request, Request):
        return "unknown"
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        try:
            import jwt

            claims = jwt.decode(
                authorization[7:],
                request.app.state.settings.jwt_secret,
                algorithms=["HS256"],
            )
            subject = claims.get("sub")
            if isinstance(subject, str):
                return f"user:{subject}"
        except jwt.InvalidTokenError:
            pass
    return get_remote_address(request)

def create_app(
    *,
    settings: Settings | None = None,
    repository: GatewayRepository | None = None,
    cache_repository: CacheRepository | None = None,
    downstream: DownstreamClient | None = None,
    readiness: ReadinessService | None = None,
) -> FastAPI:
    rate_limit: Callable[[], str] = (
        (lambda: settings.rate_limit)
        if settings is not None
        else (lambda: os.environ.get("RATE_LIMIT", "60/minute"))
    )
    app_limiter = Limiter(key_func=rate_limit_key)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        active_settings = settings or Settings.from_env()
        database: DatabaseRepository | None = None
        active_repository = repository
        active_cache = cache_repository
        active_readiness = readiness
        if active_repository is None:
            database = DatabaseRepository(active_settings.database_url)
            active_repository = SQLAlchemyGatewayRepository(database.session_factory)
        if active_cache is None and repository is None:
            active_cache = RedisCacheRepository(active_settings.redis_url)
        cache_service = (
            VerdictCacheService(active_cache, active_settings.cache_ttl_seconds)
            if active_cache is not None
            else None
        )
        active_downstream = downstream
        if active_downstream is None:
            active_downstream = (
                FakeOrchestratorClient(active_settings.run_budget_usd)
                if active_settings.fake_downstream
                else HttpOrchestratorClient(active_settings.orchestrator_url)
            )
        if active_readiness is None and database is not None and isinstance(
            active_cache, RedisCacheRepository
        ):
            active_readiness = ReadinessService(database, active_cache)

        app.state.settings = active_settings
        app.state.database = database
        app.state.user_repository = active_repository
        app.state.profile_service = ProfileService(active_repository)
        app.state.cache_service = cache_service
        app.state.gateway_service = GatewayService(
            active_repository, active_downstream, active_settings, cache_service
        )
        app.state.auth_service = AuthenticationService(
            active_repository, active_settings
        )
        app.state.downstream = active_downstream
        app.state.readiness = active_readiness
        try:
            yield
        finally:
            if isinstance(active_downstream, HttpOrchestratorClient):
                active_downstream.close()
            if isinstance(active_cache, RedisCacheRepository):
                active_cache.close()
            if database is not None:
                database.dispose()

    app = FastAPI(
        title="Idea Go/No-Go API Gateway",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.limiter = app_limiter
    def rate_limit_handler(request: Request, exc: Exception) -> Response:
        if not isinstance(exc, RateLimitExceeded):
            raise exc
        return _rate_limit_exceeded_handler(request, exc)

    app.add_exception_handler(RateLimitExceeded, rate_limit_handler)
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(DynamicCORSMiddleware)

    app.include_router(health_router)
    app.include_router(build_auth_router(app_limiter, rate_limit))
    app.include_router(build_profile_router(app_limiter, rate_limit))
    app.include_router(build_runs_router(app_limiter, rate_limit))
    app.include_router(build_ideas_router(app_limiter, rate_limit))
    return app


app = create_app()
