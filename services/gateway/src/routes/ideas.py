from collections.abc import Callable

from fastapi import APIRouter, Depends, Request
from slowapi import Limiter

from ..api_models import ChallengeRequest, WhatIfRequest
from ..auth import current_user
from ..models import User
from ..services.gateway import GatewayService


def build_ideas_router(
    limiter: Limiter, rate_limit: Callable[[], str]
) -> APIRouter:
    router = APIRouter(tags=["ideas"])

    @router.get("/ideas")
    @limiter.limit(rate_limit)
    def list_ideas(
        request: Request, user: User = Depends(current_user)
    ) -> list[dict[str, object]]:
        service: GatewayService = request.app.state.gateway_service
        return service.list_ideas(user.id)

    @router.get("/ideas/{idea_id}/versions")
    @limiter.limit(rate_limit)
    def idea_versions(
        idea_id: str,
        request: Request,
        user: User = Depends(current_user),
    ) -> list[dict[str, object]]:
        service: GatewayService = request.app.state.gateway_service
        return service.get_idea_versions(idea_id, user.id)

    @router.get("/compare")
    @limiter.limit(rate_limit)
    def compare(
        request: Request,
        a: str,
        b: str,
        user: User = Depends(current_user),
    ) -> dict[str, object]:
        service: GatewayService = request.app.state.gateway_service
        return service.compare(user.id, a, b)

    @router.post("/ideas/{idea_id}/challenge")
    @limiter.limit(rate_limit)
    def challenge(
        idea_id: str,
        payload: ChallengeRequest,
        request: Request,
        user: User = Depends(current_user),
    ) -> dict[str, object]:
        service: GatewayService = request.app.state.gateway_service
        return service.challenge(idea_id, user.id, payload.claim_id)

    @router.post("/ideas/{idea_id}/whatif")
    @limiter.limit(rate_limit)
    def whatif(
        idea_id: str,
        payload: WhatIfRequest,
        request: Request,
        user: User = Depends(current_user),
    ) -> dict[str, object]:
        service: GatewayService = request.app.state.gateway_service
        version, verdict = service.whatif(
            idea_id, user.id, payload.dimension, payload.new_score
        )
        return {"idea_id": idea_id, "version": version, "verdict": verdict}

    return router
