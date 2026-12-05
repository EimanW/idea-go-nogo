from dataclasses import dataclass

from schemas import StudentProfile


@dataclass(frozen=True)
class ProfileSnapshot:
    profile: StudentProfile
    profile_version: int
