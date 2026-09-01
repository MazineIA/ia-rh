import jwt
import pytest

from app.config import Settings
from app.interview_sessions import (
    LiveKitInterviewSessionProvider,
    build_interview_session_provider,
)


@pytest.mark.anyio
async def test_livekit_provider_mints_short_lived_room_scoped_token_without_dispatch() -> None:
    provider = LiveKitInterviewSessionProvider(
        Settings(
            environment="test",
            interview_session_provider="livekit",
            livekit_url="wss://synthetic.livekit.invalid",
            livekit_api_key="synthetic-key",
            livekit_api_secret="synthetic-secret-with-enough-entropy",
            livekit_participant_token_ttl_seconds=300,
        )
    )

    access = await provider.prepare("ivr-synthetic-room")
    claims = jwt.decode(
        access.participant_token,
        "synthetic-secret-with-enough-entropy",
        algorithms=["HS256"],
        options={"verify_aud": False},
    )

    assert access.server_url == "wss://synthetic.livekit.invalid"
    assert access.room_name == "ivr-synthetic-room"
    assert access.expires_in_seconds == 300
    assert claims["sub"].startswith("candidate-")
    assert claims["video"]["room"] == "ivr-synthetic-room"
    assert claims["video"]["roomJoin"] is True
    assert claims["video"]["canPublishData"] is False
    assert claims["exp"] - claims["nbf"] == 300


def test_livekit_provider_requires_server_credentials() -> None:
    with pytest.raises(RuntimeError, match="credentials"):
        LiveKitInterviewSessionProvider(
            Settings(environment="test", interview_session_provider="livekit")
        )


def test_fake_session_provider_is_forbidden_in_production() -> None:
    with pytest.raises(RuntimeError, match="forbidden"):
        build_interview_session_provider(
            Settings(environment="production", interview_session_provider="fake")
        )
