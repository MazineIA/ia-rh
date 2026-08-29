from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import AuthenticatedIdentity
from app.domain.organizations import MembershipRole, OrganizationMember, User, UserStatus


@dataclass(frozen=True)
class ActorContext:
    user_id: UUID
    organization_id: UUID
    role: MembershipRole
    subject: str

    def require_role(self, *allowed: MembershipRole) -> None:
        if self.role not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")


async def authorize_identity(
    session: AsyncSession,
    identity: AuthenticatedIdentity,
) -> ActorContext:
    statement = (
        select(OrganizationMember, User)
        .join(User, User.id == OrganizationMember.user_id)
        .where(
            OrganizationMember.organization_id == identity.organization_id,
            User.auth_subject == identity.subject,
            User.status == UserStatus.ACTIVE,
        )
    )
    row = (await session.execute(statement)).one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
    membership, user = row
    return ActorContext(
        user_id=user.id,
        organization_id=membership.organization_id,
        role=membership.role,
        subject=identity.subject,
    )
