from collections.abc import Callable

from fastapi import APIRouter, Depends, Request
from slowapi import Limiter

from ..api_models import LoginRequest, RegisterRequest, TokenResponse
from ..auth import AuthenticationService, current_user
from ..models import User


def build_auth_router(
    limiter: Limiter, rate_limit: Callable[[], str]
) -> APIRouter:
    router = APIRouter(prefix="/auth", tags=["auth"])

    @router.post("/register", response_model=TokenResponse)
    @limiter.limit(rate_limit)
    def register(payload: RegisterRequest, request: Request) -> TokenResponse:
        service: AuthenticationService = request.app.state.auth_service
        user = service.register(payload.email.lower(), payload.password)
        token, expires_in = service.create_access_token(user.id)
        return TokenResponse(access_token=token, expires_in=expires_in)

    @router.post("/login", response_model=TokenResponse)
    @limiter.limit(rate_limit)
    def login(payload: LoginRequest, request: Request) -> TokenResponse:
        service: AuthenticationService = request.app.state.auth_service
        user = service.authenticate(payload.email.lower(), payload.password)
        token, expires_in = service.create_access_token(user.id)
        return TokenResponse(access_token=token, expires_in=expires_in)

    @router.get("/whoami")
    def whoami(user: User = Depends(current_user)) -> dict[str, str]:
        return {"user_id": user.id}

    return router
