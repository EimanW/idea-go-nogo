from typing import Protocol

from .interfaces import ProfileRepository, SessionRepository, UserRepository


class GatewayRepository(
    UserRepository, ProfileRepository, SessionRepository, Protocol
):
    pass
