import secrets
from dataclasses import dataclass
from typing import Protocol
from uuid import uuid4

from app.config import Settings


@dataclass(frozen=True)
class SessionAccess:
    room_name: str
    participant_token: str
    expires_in_seconds: int


class InterviewSessionProvider(Protocol):
    name: str

    async def prepare(self, room_name: str | None = None) -> SessionAccess: ...


class FakeInterviewSessionProvider:
    name = "fake"

    async def prepare(self, room_name: str | None = None) -> SessionAccess:
        return SessionAccess(
            room_name=room_name or f"ivr-{uuid4().hex}",
            participant_token=f"fake_{secrets.token_urlsafe(24)}",
            expires_in_seconds=300,
        )


class UnconfiguredInterviewSessionProvider:
    name = "unconfigured"

    async def prepare(self, room_name: str | None = None) -> SessionAccess:
        del room_name
        raise RuntimeError("Interview session provider is not configured")


def build_interview_session_provider(settings: Settings) -> InterviewSessionProvider:
    if settings.interview_session_provider == "fake":
        if settings.environment not in {"development", "test"}:
            raise RuntimeError("The fake interview session provider is forbidden in production")
        return FakeInterviewSessionProvider()
    return UnconfiguredInterviewSessionProvider()
