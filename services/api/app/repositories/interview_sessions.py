from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.candidates import (
    InterviewConsent,
    InterviewResumeToken,
    InterviewSession,
    InterviewSessionStatus,
)


class InterviewConsentRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def get(self, invitation_id: UUID, notice_version: str) -> InterviewConsent | None:
        result = await self._session.scalars(
            select(InterviewConsent).where(
                InterviewConsent.organization_id == self._organization_id,
                InterviewConsent.invitation_id == invitation_id,
                InterviewConsent.notice_version == notice_version,
            )
        )
        return result.one_or_none()

    async def add(
        self,
        *,
        invitation_id: UUID,
        notice_version: str,
        microphone_ready: bool,
        audio_output_ready: bool,
        accepted_at: datetime,
    ) -> InterviewConsent:
        consent = InterviewConsent(
            organization_id=self._organization_id,
            invitation_id=invitation_id,
            notice_version=notice_version,
            microphone_ready=microphone_ready,
            audio_output_ready=audio_output_ready,
            accepted_at=accepted_at,
        )
        self._session.add(consent)
        await self._session.flush()
        return consent


class InterviewSessionRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def get_for_invitation(self, invitation_id: UUID) -> InterviewSession | None:
        result = await self._session.scalars(
            select(InterviewSession).where(
                InterviewSession.organization_id == self._organization_id,
                InterviewSession.invitation_id == invitation_id,
            )
        )
        return result.one_or_none()

    async def get(
        self, interview_session_id: UUID, *, for_update: bool = False
    ) -> InterviewSession | None:
        statement = select(InterviewSession).where(
            InterviewSession.organization_id == self._organization_id,
            InterviewSession.id == interview_session_id,
        )
        if for_update:
            statement = statement.with_for_update()
        result = await self._session.scalars(statement)
        return result.one_or_none()

    async def add(
        self,
        *,
        application_id: UUID,
        invitation_id: UUID,
        consent_id: UUID,
        interview_plan_id: UUID,
        room_name: str,
    ) -> InterviewSession:
        interview_session = InterviewSession(
            organization_id=self._organization_id,
            application_id=application_id,
            invitation_id=invitation_id,
            consent_id=consent_id,
            interview_plan_id=interview_plan_id,
            status=InterviewSessionStatus.READY,
            room_name=room_name,
        )
        self._session.add(interview_session)
        await self._session.flush()
        return interview_session


class InterviewResumeTokenRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID | None = None) -> None:
        self._session = session
        self._organization_id = organization_id

    async def add(
        self,
        *,
        organization_id: UUID,
        interview_session_id: UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> InterviewResumeToken:
        token = InterviewResumeToken(
            organization_id=organization_id,
            interview_session_id=interview_session_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self._session.add(token)
        await self._session.flush()
        return token

    async def get_by_hash(self, token_hash: str) -> InterviewResumeToken | None:
        statement = select(InterviewResumeToken).where(
            InterviewResumeToken.token_hash == token_hash
        )
        if self._organization_id is not None:
            statement = statement.where(
                InterviewResumeToken.organization_id == self._organization_id
            )
        result = await self._session.scalars(statement)
        return result.one_or_none()
