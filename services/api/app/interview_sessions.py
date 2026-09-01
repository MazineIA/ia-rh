import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol
from uuid import uuid4

from livekit import api

from app.config import Settings


@dataclass(frozen=True)
class SessionAccess:
    server_url: str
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
            server_url="ws://fake.invalid",
            room_name=room_name or f"ivr-{uuid4().hex}",
            participant_token=f"fake_{secrets.token_urlsafe(24)}",
            expires_in_seconds=300,
        )


class UnconfiguredInterviewSessionProvider:
    name = "unconfigured"

    async def prepare(self, room_name: str | None = None) -> SessionAccess:
        del room_name
        raise RuntimeError("Interview session provider is not configured")


class LiveKitInterviewSessionProvider:
    name = "livekit"

    def __init__(self, settings: Settings) -> None:
        if (
            not settings.livekit_url
            or not settings.livekit_api_key
            or not settings.livekit_api_secret
        ):
            raise RuntimeError("LiveKit credentials are not configured")
        self._url = settings.livekit_url
        self._api_key = settings.livekit_api_key
        self._api_secret = settings.livekit_api_secret.get_secret_value()
        self._agent_name = settings.livekit_agent_name
        self._ttl_seconds = settings.livekit_participant_token_ttl_seconds

    async def prepare(self, room_name: str | None = None) -> SessionAccess:
        should_dispatch = room_name is None
        resolved_room = room_name or f"ivr-{uuid4().hex}"
        if should_dispatch:
            livekit_api = api.LiveKitAPI(
                self._url,
                api_key=self._api_key,
                api_secret=self._api_secret,
            )
            try:
                await livekit_api.agent_dispatch.create_dispatch(
                    api.CreateAgentDispatchRequest(
                        agent_name=self._agent_name,
                        room=resolved_room,
                        metadata="{}",
                    )
                )
            finally:
                await livekit_api.aclose()
        participant_token = (
            api.AccessToken(self._api_key, self._api_secret)
            .with_identity(f"candidate-{uuid4().hex}")
            .with_name("Candidate")
            .with_ttl(timedelta(seconds=self._ttl_seconds))
            .with_grants(
                api.VideoGrants(
                    room_join=True,
                    room=resolved_room,
                    can_publish=True,
                    can_subscribe=True,
                    can_publish_data=False,
                )
            )
            .to_jwt()
        )
        return SessionAccess(
            server_url=self._url,
            room_name=resolved_room,
            participant_token=participant_token,
            expires_in_seconds=self._ttl_seconds,
        )


def build_interview_session_provider(settings: Settings) -> InterviewSessionProvider:
    if settings.interview_session_provider == "fake":
        if settings.environment not in {"development", "test"}:
            raise RuntimeError("The fake interview session provider is forbidden in production")
        return FakeInterviewSessionProvider()
    if settings.interview_session_provider == "livekit":
        return LiveKitInterviewSessionProvider(settings)
    return UnconfiguredInterviewSessionProvider()
