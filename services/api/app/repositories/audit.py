from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.organizations import AuditEvent


class AuditRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def record(
        self,
        *,
        actor_user_id: UUID | None,
        action: str,
        target_type: str,
        target_id: UUID | None = None,
        detail: str | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            organization_id=self._organization_id,
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            detail=detail,
        )
        self._session.add(event)
        await self._session.flush()
        return event
