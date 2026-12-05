from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from slowapi import Limiter

from schemas import StudentProfile

from ..api_models import ProfileResponse
from ..auth import current_user
from ..models import User
from ..services.profile import ProfileService


def build_profile_router(
    limiter: Limiter, rate_limit: Callable[[], str]
) -> APIRouter:
    router = APIRouter(tags=["profile"])

    @router.get("/profile", response_model=ProfileResponse)
    @limiter.limit(rate_limit)
    def get_profile(request: Request, user: User = Depends(current_user)) -> ProfileResponse:
        service: ProfileService = request.app.state.profile_service
        snapshot = service.get_profile(user.id)
        if snapshot is None:
            raise HTTPException(status_code=404, detail="Profile not found")
        return ProfileResponse(
            profile=snapshot.profile, profile_version=snapshot.profile_version
        )

    @router.put("/profile", response_model=ProfileResponse)
    @limiter.limit(rate_limit)
    def update_profile(
        payload: StudentProfile,
        request: Request,
        user: User = Depends(current_user),
    ) -> ProfileResponse:
        service: ProfileService = request.app.state.profile_service
        if payload.user_id != user.id:
            raise HTTPException(status_code=403, detail="Cannot update another user's profile")
        snapshot = service.update_profile(user.id, payload)
        return ProfileResponse(
            profile=snapshot.profile, profile_version=snapshot.profile_version
        )

    return router
