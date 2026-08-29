from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.organizations import MembershipRole, Organization, OrganizationMember, User


class OrganizationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, *, name: str, slug: str) -> Organization:
        organization = Organization(name=name, slug=slug)
        self._session.add(organization)
        await self._session.flush()
        return organization


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, *, auth_subject: str, name: str, email: str) -> User:
        user = User(auth_subject=auth_subject, name=name, email=email)
        self._session.add(user)
        await self._session.flush()
        return user


class MembershipRepository:
    """Membership access bound to exactly one organization."""

    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def add(self, *, user_id: UUID, role: MembershipRole) -> OrganizationMember:
        membership = OrganizationMember(
            organization_id=self._organization_id,
            user_id=user_id,
            role=role,
        )
        self._session.add(membership)
        await self._session.flush()
        return membership

    async def get(self, user_id: UUID) -> OrganizationMember | None:
        statement = select(OrganizationMember).where(
            OrganizationMember.organization_id == self._organization_id,
            OrganizationMember.user_id == user_id,
        )
        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def list(self) -> list[OrganizationMember]:
        statement = (
            select(OrganizationMember)
            .where(OrganizationMember.organization_id == self._organization_id)
            .order_by(OrganizationMember.created_at, OrganizationMember.user_id)
        )
        result = await self._session.scalars(statement)
        return list(result)
