import json
from collections.abc import Callable, Iterator

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from slowapi import Limiter

from ..api_models import (
    AnswerRequest,
    ApproveRequest,
    DiscoverRequest,
    RunResponse,
    RunStatusResponse,
    ValidateRequest,
)
from ..auth import current_user
from ..downstream import DownstreamClient, RealOrchestratorClient
from ..models import User
from ..services.gateway import GatewayService


def build_runs_router(
    limiter: Limiter, rate_limit: Callable[[], str]
) -> APIRouter:
    router = APIRouter(tags=["runs"])

    @router.post("/discover", response_model=RunResponse)
    @limiter.limit(rate_limit)
    def discover(
        payload: DiscoverRequest,
        request: Request,
        user: User = Depends(current_user),
    ) -> RunResponse:
        service: GatewayService = request.app.state.gateway_service
        run_id, cache_hit = service.create_discover(user.id, payload)
        return RunResponse(run_id=run_id, cache_hit=cache_hit)

    @router.post("/validate", response_model=RunResponse)
    @limiter.limit(rate_limit)
    def validate(
        payload: ValidateRequest,
        request: Request,
        user: User = Depends(current_user),
    ) -> RunResponse:
        service: GatewayService = request.app.state.gateway_service
        run_id, cache_hit = service.create_validate(user.id, payload)
        return RunResponse(run_id=run_id, cache_hit=cache_hit)

    @router.get("/runs/{run_id}", response_model=RunStatusResponse)
    @limiter.limit(rate_limit)
    def get_run(
        run_id: str,
        request: Request,
        user: User = Depends(current_user),
    ) -> dict[str, object]:
        service: GatewayService = request.app.state.gateway_service
        return service.get_run(run_id, user.id)

    @router.get("/runs/{run_id}/events")
    @limiter.limit(rate_limit)
    def events(
        run_id: str,
        request: Request,
        user: User = Depends(current_user),
    ) -> StreamingResponse:
        service: GatewayService = request.app.state.gateway_service
        service.authorize_run(run_id, user.id)
        downstream: DownstreamClient = request.app.state.downstream

        def stream() -> Iterator[str]:
            frames = (downstream.stream_frames(run_id) if isinstance(downstream, RealOrchestratorClient)
                      else downstream.stream_events(run_id))
            for event in frames:
                if event is None:
                    yield ": keep-alive\n\n"
                    continue
                if isinstance(downstream, RealOrchestratorClient) and event.type in {"done", "error"}:
                    snapshot = service.get_run(run_id, user.id)
                    if event.type == "done":
                        event.detail = {"status": snapshot["status"], "result": snapshot["result"]}
                yield f"data: {json.dumps(event.model_dump(mode='json'))}\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream")

    @router.post("/runs/{run_id}/answer")
    @limiter.limit(rate_limit)
    def answer(
        run_id: str,
        payload: AnswerRequest,
        request: Request,
        user: User = Depends(current_user),
    ) -> dict[str, object]:
        service: GatewayService = request.app.state.gateway_service
        return service.answer(run_id, user.id, payload.question_id, payload.answer)

    @router.post("/runs/{run_id}/approve")
    @limiter.limit(rate_limit)
    def approve(
        run_id: str,
        payload: ApproveRequest,
        request: Request,
        user: User = Depends(current_user),
    ) -> dict[str, object]:
        service: GatewayService = request.app.state.gateway_service
        return service.approve(run_id, user.id, payload.approve)

    return router
