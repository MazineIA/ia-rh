import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.domain.candidates import (
    ApplicationStatus,
    InterviewConsent,
    InterviewSession,
    InterviewSessionStatus,
    Invitation,
    InvitationStatus,
    transition_application,
)
from app.interview_sessions import InterviewSessionProvider, SessionAccess
from app.repositories.audit import AuditRepository
from app.repositories.candidates import ApplicationRepository
from app.repositories.interview_plans import InterviewPlanRepository
from app.repositories.interview_sessions import (
    InterviewConsentRepository,
    InterviewResumeTokenRepository,
    InterviewSessionRepository,
)
from app.repositories.invitations import InvitationRepository
from app.services.invitations import hash_invitation_token


@dataclass(frozen=True)
class StartedInterview:
    interview_session: InterviewSession
    access: SessionAccess
    resume_token: str


class PublicInterviewSessionService:
    def __init__(
        self,
        session: AsyncSession,
        provider: InterviewSessionProvider,
        settings: Settings,
    ) -> None:
        self._session = session
        self._provider = provider
        self._settings = settings

    async def consent(
        self,
        token: str,
        *,
        notice_version: str,
        microphone_ready: bool,
        audio_output_ready: bool,
    ) -> InterviewConsent:
        invitation = await self._locked_invitation(token)
        self._validate_invitation(invitation)
        if notice_version != self._settings.interview_notice_version:
            raise HTTPException(status_code=409, detail="Interview notice version is outdated")
        if not microphone_ready or not audio_output_ready:
            raise HTTPException(status_code=422, detail="Audio preflight is required")
        consents = InterviewConsentRepository(self._session, invitation.organization_id)
        existing = await consents.get(invitation.id, notice_version)
        if existing is not None:
            return existing
        consent = await consents.add(
            invitation_id=invitation.id,
            notice_version=notice_version,
            microphone_ready=microphone_ready,
            audio_output_ready=audio_output_ready,
            accepted_at=datetime.now(UTC),
        )
        await AuditRepository(self._session, invitation.organization_id).record(
            actor_user_id=None,
            action="interview_consent.accepted",
            target_type="interview_consent",
            target_id=consent.id,
        )
        return consent

    async def start(self, token: str) -> StartedInterview:
        invitation = await self._locked_invitation(token)
        self._validate_invitation(invitation, enforce_attempt_limit=False)
        sessions = InterviewSessionRepository(self._session, invitation.organization_id)
        existing = await sessions.get_for_invitation(invitation.id)
        if existing is not None:
            access = await self._provider.prepare(existing.room_name)
            resume_token = await self._issue_resume_token(existing)
            return StartedInterview(existing, access, resume_token)
        if invitation.attempts >= invitation.max_attempts:
            raise HTTPException(status_code=429, detail="Invitation attempt limit reached")
        consents = InterviewConsentRepository(self._session, invitation.organization_id)
        consent = await consents.get(invitation.id, self._settings.interview_notice_version)
        if consent is None:
            raise HTTPException(status_code=409, detail="Interview consent is required")
        plan = await InterviewPlanRepository(
            self._session, invitation.organization_id
        ).get_latest_approved(invitation.application_id)
        if plan is None:
            raise HTTPException(status_code=409, detail="An approved interview plan is required")
        access = await self._provider.prepare()
        interview_session = await sessions.add(
            application_id=invitation.application_id,
            invitation_id=invitation.id,
            consent_id=consent.id,
            interview_plan_id=plan.id,
            room_name=access.room_name,
        )
        application = await ApplicationRepository(self._session, invitation.organization_id).get(
            invitation.application_id
        )
        if application is None or application.status is not ApplicationStatus.INVITED:
            raise HTTPException(status_code=409, detail="Application cannot start an interview")
        transition_application(application, ApplicationStatus.INTERVIEW_IN_PROGRESS)
        interview_session.status = InterviewSessionStatus.IN_PROGRESS
        interview_session.started_at = datetime.now(UTC)
        interview_session.last_heartbeat_at = interview_session.started_at
        invitation.attempts += 1
        resume_token = await self._issue_resume_token(interview_session)
        await AuditRepository(self._session, invitation.organization_id).record(
            actor_user_id=None,
            action="interview_session.started",
            target_type="interview_session",
            target_id=interview_session.id,
        )
        return StartedInterview(interview_session, access, resume_token)

    async def resume(self, resume_token: str) -> StartedInterview:
        interview_session = await self._session_for_resume_token(resume_token)
        if interview_session.status is InterviewSessionStatus.COMPLETED:
            raise HTTPException(status_code=409, detail="Interview is already completed")
        interview_session.status = InterviewSessionStatus.IN_PROGRESS
        interview_session.disconnected_at = None
        interview_session.last_heartbeat_at = datetime.now(UTC)
        access = await self._provider.prepare(interview_session.room_name)
        refreshed_token = await self._issue_resume_token(interview_session)
        await self._audit_session(interview_session, "interview_session.resumed")
        return StartedInterview(interview_session, access, refreshed_token)

    async def heartbeat(self, resume_token: str) -> InterviewSession:
        interview_session = await self._session_for_resume_token(resume_token)
        if interview_session.status is InterviewSessionStatus.COMPLETED:
            return interview_session
        interview_session.last_heartbeat_at = datetime.now(UTC)
        return interview_session

    async def disconnect(self, resume_token: str) -> InterviewSession:
        interview_session = await self._session_for_resume_token(resume_token)
        if interview_session.status is InterviewSessionStatus.COMPLETED:
            return interview_session
        interview_session.status = InterviewSessionStatus.DISCONNECTED
        interview_session.disconnected_at = datetime.now(UTC)
        await self._audit_session(interview_session, "interview_session.disconnected")
        return interview_session

    async def complete(self, resume_token: str) -> InterviewSession:
        interview_session = await self._session_for_resume_token(resume_token)
        if interview_session.status is InterviewSessionStatus.COMPLETED:
            return interview_session
        interview_session.status = InterviewSessionStatus.COMPLETED
        interview_session.completed_at = datetime.now(UTC)
        application = await ApplicationRepository(
            self._session, interview_session.organization_id
        ).get(interview_session.application_id)
        if application is None:
            raise HTTPException(status_code=409, detail="Interview application is unavailable")
        if application.status is ApplicationStatus.INTERVIEW_IN_PROGRESS:
            transition_application(application, ApplicationStatus.INTERVIEW_COMPLETED)
        elif application.status is not ApplicationStatus.INTERVIEW_COMPLETED:
            raise HTTPException(status_code=409, detail="Application cannot complete interview")
        await self._audit_session(interview_session, "interview_session.completed")
        return interview_session

    async def _issue_resume_token(self, interview_session: InterviewSession) -> str:
        raw_token = secrets.token_urlsafe(32)
        await InterviewResumeTokenRepository(self._session).add(
            organization_id=interview_session.organization_id,
            interview_session_id=interview_session.id,
            token_hash=self._hash_resume_token(raw_token),
            expires_at=datetime.now(UTC)
            + timedelta(hours=self._settings.interview_resume_token_ttl_hours),
        )
        return raw_token

    async def _session_for_resume_token(self, raw_token: str) -> InterviewSession:
        token = await InterviewResumeTokenRepository(self._session).get_by_hash(
            self._hash_resume_token(raw_token)
        )
        if token is None:
            raise HTTPException(status_code=404, detail="Resume token is invalid")
        if token.expires_at <= datetime.now(UTC):
            raise HTTPException(status_code=410, detail="Resume token has expired")
        interview_session = await InterviewSessionRepository(
            self._session, token.organization_id
        ).get(token.interview_session_id, for_update=True)
        if interview_session is None:
            raise HTTPException(status_code=404, detail="Interview session is unavailable")
        return interview_session

    async def _audit_session(self, interview_session: InterviewSession, action: str) -> None:
        await AuditRepository(self._session, interview_session.organization_id).record(
            actor_user_id=None,
            action=action,
            target_type="interview_session",
            target_id=interview_session.id,
        )

    @staticmethod
    def _hash_resume_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("ascii")).hexdigest()

    async def _locked_invitation(self, token: str) -> Invitation:
        invitation = await InvitationRepository(self._session).get_by_hash(
            hash_invitation_token(token), for_update=True
        )
        if invitation is None:
            raise HTTPException(status_code=404, detail="Invitation is invalid")
        return invitation

    @staticmethod
    def _validate_invitation(invitation: Invitation, *, enforce_attempt_limit: bool = True) -> None:
        if invitation.status is not InvitationStatus.ACTIVE:
            raise HTTPException(status_code=404, detail="Invitation is invalid")
        if invitation.expires_at <= datetime.now(UTC):
            raise HTTPException(status_code=410, detail="Invitation has expired")
        if enforce_attempt_limit and invitation.attempts >= invitation.max_attempts:
            raise HTTPException(status_code=429, detail="Invitation attempt limit reached")
