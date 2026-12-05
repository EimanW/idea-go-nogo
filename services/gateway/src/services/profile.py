from schemas import StudentProfile

from ..domain import ProfileSnapshot
from ..repositories.interfaces import ProfileRepository


class ProfileService:
    def __init__(self, repository: ProfileRepository) -> None:
        self._repository = repository

    def get_profile(self, user_id: str) -> ProfileSnapshot | None:
        return self._repository.get_profile(user_id)

    def update_profile(
        self, user_id: str, profile: StudentProfile
    ) -> ProfileSnapshot:
        if profile.user_id != user_id:
            raise ValueError("profile user_id must match the requested user")
        return self._repository.save_profile(profile)
