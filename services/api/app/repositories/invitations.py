from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.candidates import Invitation, InvitationStatus


class InvitationRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID | None = None) -> None:
        self._session = session
        self._organization_id = organization_id

    async def add(
        self, *, application_id: UUID, token_hash: str, expires_at: datetime, max_attempts: int
    ) -> Invitation:
        assert self._organization_id is not None
        invitation = Invitation(
            organization_id=self._organization_id,
            application_id=application_id,
            token_hash=token_hash,
            expires_at=expires_at,
            max_attempts=max_attempts,
        )
        self._session.add(invitation)
        await self._session.flush()
        return invitation

    async def get_by_hash(self, token_hash: str, *, for_update: bool = False) -> Invitation | None:
        statement = select(Invitation).where(Invitation.token_hash == token_hash)
        if self._organization_id is not None:
            statement = statement.where(Invitation.organization_id == self._organization_id)
        if for_update:
            statement = statement.with_for_update()
        result = await self._session.scalars(statement)
        return result.one_or_none()

    async def revoke_active(self, application_id: UUID) -> None:
        result = await self._session.scalars(
            select(Invitation).where(
                Invitation.organization_id == self._organization_id,
                Invitation.application_id == application_id,
                Invitation.status == InvitationStatus.ACTIVE,
            )
        )
        for invitation in result.all():
            invitation.status = InvitationStatus.REVOKED
