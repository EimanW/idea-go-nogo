from dataclasses import dataclass

from redis import RedisError
from sqlalchemy.exc import SQLAlchemyError

from ..repositories.interfaces import CacheHealthCheck, DatabaseHealthCheck


@dataclass(frozen=True)
class ReadinessStatus:
    database: bool
    redis: bool

    @property
    def ready(self) -> bool:
        return self.database and self.redis


class ReadinessService:
    def __init__(
        self,
        database: DatabaseHealthCheck,
        cache: CacheHealthCheck,
    ) -> None:
        self._database = database
        self._cache = cache

    def check(self) -> ReadinessStatus:
        try:
            self._database.check_connection()
        except SQLAlchemyError:
            database_ready = False
        else:
            database_ready = True

        try:
            redis_ready = self._cache.ping()
        except RedisError:
            redis_ready = False
        return ReadinessStatus(database=database_ready, redis=redis_ready)
