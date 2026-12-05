from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .repositories import (
    DatabaseRepository,
    RedisCacheRepository,
    SQLAlchemyGatewayRepository,
)
from .routes.health import router as health_router
from .services import ProfileService, ReadinessService, VerdictCacheService
from .settings import Settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings.from_env()
    database = DatabaseRepository(settings.database_url)
    cache_repository = RedisCacheRepository(settings.redis_url)
    app.state.database = database
    app.state.cache_repository = cache_repository
    app.state.profile_service = ProfileService(
        SQLAlchemyGatewayRepository(database.session_factory)
    )
    app.state.cache_service = VerdictCacheService(
        cache_repository, settings.cache_ttl_seconds
    )
    app.state.readiness = ReadinessService(database, cache_repository)
    try:
        yield
    finally:
        cache_repository.close()
        database.dispose()


app = FastAPI(title="Idea Go/No-Go Gateway Data Layer", lifespan=lifespan)
app.include_router(health_router)
