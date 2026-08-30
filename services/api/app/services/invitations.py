import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException

from app.authorization import ActorContext
from app.domain.candidates import (
    ApplicationStatus,
    Invitation,
    InvitationStatus,
    transition_application,
)
from app.domain.organizations import MembershipRole
from app.repositories.audit import AuditRepository
from app.repositories.candidates import ApplicationRepository
from app.repositories.invitations import InvitationRepository


@dataclass(frozen=True)
class IssuedInvitation:
    invitation: Invitation
    token: str


def hash_invitation_token(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


class InvitationService:
    def __init__(
        self,
        invitations: InvitationRepository,
        applications: ApplicationRepository,
        audit: AuditRepository,
        actor: ActorContext,
    ) -> None:
        self._invitations = invitations
        self._applications = applications
        self._audit = audit
        self._actor = actor

    async def issue(
        self, *, application_id: UUID, expires_in_hours: int, max_attempts: int
    ) -> IssuedInvitation:
        self._actor.require_role(MembershipRole.OWNER, MembershipRole.RECRUITER)
        application = await self._applications.get(application_id)
        if application is None:
            raise HTTPException(status_code=404, detail="Application not found")
        if application.status not in {ApplicationStatus.DRAFT, ApplicationStatus.INVITED}:
            raise HTTPException(status_code=409, detail="Application cannot be invited")
        await self._invitations.revoke_active(application_id)
        token = secrets.token_urlsafe(32)
        invitation = await self._invitations.add(
            application_id=application_id,
            token_hash=hash_invitation_token(token),
            expires_at=datetime.now(UTC) + timedelta(hours=expires_in_hours),
            max_attempts=max_attempts,
        )
        if application.status is ApplicationStatus.DRAFT:
            transition_application(application, ApplicationStatus.INVITED)
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action="invitation.issued",
            target_type="invitation",
            target_id=invitation.id,
        )
        return IssuedInvitation(invitation, token)


class PublicInvitationService:
    def __init__(self, invitations: InvitationRepository) -> None:
        self._invitations = invitations

    async def resolve(self, token: str, *, consume_attempt: bool = False) -> Invitation:
        invitation = await self._invitations.get_by_hash(
            hash_invitation_token(token), for_update=consume_attempt
        )
        now = datetime.now(UTC)
        if invitation is None or invitation.status is not InvitationStatus.ACTIVE:
            raise HTTPException(status_code=404, detail="Invitation is invalid")
        if invitation.expires_at <= now:
            raise HTTPException(status_code=410, detail="Invitation has expired")
        if invitation.attempts >= invitation.max_attempts:
            raise HTTPException(status_code=429, detail="Invitation attempt limit reached")
        if consume_attempt:
            invitation.attempts += 1
        return invitation
