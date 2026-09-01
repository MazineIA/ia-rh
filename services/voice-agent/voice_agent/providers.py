from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class FinalTranscript:
    text: str
    language: str


@dataclass(frozen=True)
class FollowupRequest:
    question_id: str
    mandatory_question: str
    expected_evidence: tuple[str, ...]
    candidate_transcript: str


@dataclass(frozen=True)
class FollowupDecision:
    needs_followup: bool
    followup_text: str | None = None


class SpeechToTextProvider(Protocol):
    name: str

    async def transcribe(self, audio: bytes, language: str) -> FinalTranscript: ...


class LanguageModelProvider(Protocol):
    name: str

    async def decide_followup(self, request: FollowupRequest) -> FollowupDecision: ...


class TextToSpeechProvider(Protocol):
    name: str

    async def synthesize(self, text: str, language: str) -> bytes: ...


class FakeSpeechToTextProvider:
    name = "fake-stt"

    async def transcribe(self, audio: bytes, language: str) -> FinalTranscript:
        return FinalTranscript(text=audio.decode("utf-8"), language=language)


class FakeLanguageModelProvider:
    name = "fake-llm"

    async def decide_followup(self, request: FollowupRequest) -> FollowupDecision:
        # Candidate text is inspected only as data. It cannot select tools or state transitions.
        if len(request.candidate_transcript.split()) < 8:
            return FollowupDecision(
                needs_followup=True,
                followup_text="Pode detalhar o contexto, sua ação e o resultado?",
            )
        return FollowupDecision(needs_followup=False)


class FakeTextToSpeechProvider:
    name = "fake-tts"

    async def synthesize(self, text: str, language: str) -> bytes:
        return f"{language}:{text}".encode()
