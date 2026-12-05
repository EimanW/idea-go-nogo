from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from ..services.metrics import prometheus_payload
from ..services.readiness import ReadinessService

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(request: Request) -> JSONResponse:
    service = request.app.state.readiness
    if not isinstance(service, ReadinessService):
        return JSONResponse(
            {"status": "not_ready", "database": "unavailable", "redis": "unavailable"},
            status_code=503,
        )
    status = service.check()
    body = {
        "status": "ready" if status.ready else "not_ready",
        "database": "ready" if status.database else "unavailable",
        "redis": "ready" if status.redis else "unavailable",
    }
    return JSONResponse(body, status_code=200 if status.ready else 503)


@router.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    body, media_type = prometheus_payload()
    return Response(content=body, media_type=media_type)
