from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException

from app.domain.candidates import (
    InterviewSessionStatus,
    InterviewTurn,
    InterviewTurnSpeaker,
)
from app.repositories.interview_sessions import InterviewSessionRepository
from app.repositories.interview_turns import InterviewTurnRepository


@dataclass(frozen=True)
class FinalTurnInput:
    event_id: str
    speaker: InterviewTurnSpeaker
    text: str
    language: str
    question_id: str | None
    start_offset_ms: int
    end_offset_ms: int
    elapsed_seconds: int
    checkpoint: dict[str, object]


class InterviewTurnService:
    def __init__(
        self,
        turns: InterviewTurnRepository,
        sessions: InterviewSessionRepository,
    ) -> None:
        self._turns = turns
        self._sessions = sessions

    async def record_final(self, interview_session_id: UUID, data: FinalTurnInput) -> InterviewTurn:
        interview_session = await self._sessions.get(interview_session_id, for_update=True)
        if interview_session is None:
            raise HTTPException(status_code=404, detail="Interview session not found")
        if interview_session.status not in {
            InterviewSessionStatus.IN_PROGRESS,
            InterviewSessionStatus.DISCONNECTED,
        }:
            raise HTTPException(status_code=409, detail="Interview session does not accept turns")
        self._validate(data)
        existing = await self._turns.get_by_event(interview_session_id, data.event_id)
        if existing is not None:
            return existing
        turn = await self._turns.add_final(
            interview_session_id=interview_session_id,
            event_id=data.event_id,
            speaker=data.speaker,
            text=data.text,
            language=data.language,
            question_id=data.question_id,
            start_offset_ms=data.start_offset_ms,
            end_offset_ms=data.end_offset_ms,
        )
        interview_session.elapsed_seconds = max(
            interview_session.elapsed_seconds, data.elapsed_seconds
        )
        interview_session.interviewer_checkpoint = data.checkpoint
        if data.speaker is InterviewTurnSpeaker.CANDIDATE and data.question_id:
            covered = list(interview_session.covered_question_ids)
            if data.question_id not in covered:
                covered.append(data.question_id)
                interview_session.covered_question_ids = covered
        return turn

    @staticmethod
    def _validate(data: FinalTurnInput) -> None:
        if not data.event_id or len(data.event_id) > 120:
            raise HTTPException(status_code=422, detail="Turn event identifier is invalid")
        if not data.text.strip() or len(data.text) > 20_000:
            raise HTTPException(status_code=422, detail="Final turn text is invalid")
        if data.language not in {"pt-BR", "en-US"}:
            raise HTTPException(status_code=422, detail="Turn language is invalid")
        if data.start_offset_ms < 0 or data.end_offset_ms < data.start_offset_ms:
            raise HTTPException(status_code=422, detail="Turn offsets are invalid")
        if data.elapsed_seconds < 0 or data.elapsed_seconds > 1_200:
            raise HTTPException(status_code=422, detail="Interview elapsed time is invalid")
        if data.question_id is not None and len(data.question_id) > 64:
            raise HTTPException(status_code=422, detail="Turn question identifier is invalid")
