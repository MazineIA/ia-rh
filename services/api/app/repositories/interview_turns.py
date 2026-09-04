from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.candidates import InterviewTurn, InterviewTurnSpeaker


class InterviewTurnRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def get_by_event(self, interview_session_id: UUID, event_id: str) -> InterviewTurn | None:
        result = await self._session.scalars(
            select(InterviewTurn).where(
                InterviewTurn.organization_id == self._organization_id,
                InterviewTurn.interview_session_id == interview_session_id,
                InterviewTurn.event_id == event_id,
            )
        )
        return result.one_or_none()

    async def list_final(self, interview_session_id: UUID) -> list[InterviewTurn]:
        result = await self._session.scalars(
            select(InterviewTurn)
            .where(
                InterviewTurn.organization_id == self._organization_id,
                InterviewTurn.interview_session_id == interview_session_id,
                InterviewTurn.is_final.is_(True),
            )
            .order_by(InterviewTurn.sequence)
        )
        return list(result)

    async def add_final(
        self,
        *,
        interview_session_id: UUID,
        event_id: str,
        speaker: InterviewTurnSpeaker,
        text: str,
        language: str,
        question_id: str | None,
        start_offset_ms: int,
        end_offset_ms: int,
    ) -> InterviewTurn:
        await self._session.scalar(
            select(func.pg_advisory_xact_lock(func.hashtextextended(str(interview_session_id), 0)))
        )
        existing = await self.get_by_event(interview_session_id, event_id)
        if existing is not None:
            return existing
        sequence = await self._session.scalar(
            select(func.coalesce(func.max(InterviewTurn.sequence), 0) + 1).where(
                InterviewTurn.organization_id == self._organization_id,
                InterviewTurn.interview_session_id == interview_session_id,
            )
        )
        turn = InterviewTurn(
            organization_id=self._organization_id,
            interview_session_id=interview_session_id,
            event_id=event_id,
            sequence=sequence,
            speaker=speaker,
            text=text,
            language=language,
            question_id=question_id,
            start_offset_ms=start_offset_ms,
            end_offset_ms=end_offset_ms,
            is_final=True,
        )
        self._session.add(turn)
        await self._session.flush()
        return turn
