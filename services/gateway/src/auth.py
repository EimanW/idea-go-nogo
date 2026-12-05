from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import IntegrityError

from .models import User
from .repositories.interfaces import UserRepository
from .settings import Settings

bearer = HTTPBearer(auto_error=False)


class AuthenticationService:
    def __init__(self, repository: UserRepository, settings: Settings) -> None:
        self._repository = repository
        self._settings = settings

    def register(self, email: str, password: str) -> User:
        if self._repository.get_user_by_email(email) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email is already registered",
            )
        password_hash = bcrypt.hashpw(
            password.encode("utf-8"), bcrypt.gensalt()
        ).decode("ascii")
        try:
            return self._repository.create_user(email, password_hash)
        except IntegrityError as exc:
            if self._repository.get_user_by_email(email) is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email is already registered",
                ) from exc
            raise

    def authenticate(self, email: str, password: str) -> User:
        user = self._repository.get_user_by_email(email)
        valid = user is not None and bcrypt.checkpw(
            password.encode("utf-8"), user.password_hash.encode("ascii")
        )
        if not valid or user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return user

    def create_access_token(self, user_id: str) -> tuple[str, int]:
        expires_in = self._settings.jwt_expire_minutes * 60
        expires_at = datetime.now(UTC) + timedelta(seconds=expires_in)
        token = jwt.encode(
            {"sub": user_id, "exp": expires_at},
            self._settings.jwt_secret,
            algorithm="HS256",
        )
        return token, expires_in


def current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    settings: Settings = request.app.state.settings
    repository: UserRepository = request.app.state.user_repository
    try:
        claims = jwt.decode(
            credentials.credentials, settings.jwt_secret, algorithms=["HS256"]
        )
        user_id = claims.get("sub")
        if not isinstance(user_id, str):
            raise jwt.InvalidTokenError("Token subject is missing")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    user = repository.get_user(user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    request.state.user_id = user.id
    return user
