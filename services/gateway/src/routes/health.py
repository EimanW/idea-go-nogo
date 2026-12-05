from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..services.readiness import ReadinessService

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(request: Request) -> JSONResponse:
    service = request.app.state.readiness
    if not isinstance(service, ReadinessService):
        raise RuntimeError("readiness service was not initialized")
    status = service.check()
    body = {
        "status": "ready" if status.ready else "not_ready",
        "database": "ready" if status.database else "unavailable",
        "redis": "ready" if status.redis else "unavailable",
    }
    return JSONResponse(body, status_code=200 if status.ready else 503)
