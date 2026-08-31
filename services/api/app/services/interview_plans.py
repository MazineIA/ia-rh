from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError

from app.authorization import ActorContext
from app.domain.candidates import InterviewPlanRun, InterviewPlanStatus
from app.domain.organizations import MembershipRole
from app.domain.vacancies import RubricStatus
from app.interview_plans import InterviewPlan, InterviewPlanProvider, PlanningInput, validate_plan
from app.repositories.audit import AuditRepository
from app.repositories.candidates import ApplicationRepository
from app.repositories.interview_plans import InterviewPlanRepository
from app.repositories.profiles import CandidateProfileRepository
from app.repositories.vacancies import RubricRepository


class InterviewPlanService:
    def __init__(
        self,
        plans: InterviewPlanRepository,
        applications: ApplicationRepository,
        profiles: CandidateProfileRepository,
        rubrics: RubricRepository,
        audit: AuditRepository,
        provider: InterviewPlanProvider,
        actor: ActorContext,
    ) -> None:
        self._plans = plans
        self._applications = applications
        self._profiles = profiles
        self._rubrics = rubrics
        self._audit = audit
        self._provider = provider
        self._actor = actor

    async def generate(self, application_id: UUID, duration_seconds: int) -> InterviewPlanRun:
        self._actor.require_role(MembershipRole.OWNER, MembershipRole.RECRUITER)
        application = await self._applications.get(application_id)
        if application is None:
            raise HTTPException(status_code=404, detail="Application not found")
        rubric = await self._rubrics.get_with_competencies(application.rubric_version_id)
        if rubric is None or rubric.status is not RubricStatus.PUBLISHED:
            raise HTTPException(status_code=409, detail="Application rubric must be published")
        profile = await self._profiles.get_latest_reviewed(application.candidate_id)
        if profile is None:
            raise HTTPException(status_code=409, detail="A reviewed candidate profile is required")
        competencies = [
            {
                "id": item.id,
                "name": item.name,
                "question": item.question,
                "expected_evidence": item.expected_evidence,
            }
            for item in rubric.competencies
        ]
        planning_input = PlanningInput(
            language=profile.language,
            duration_seconds=duration_seconds,
            competencies=competencies,
            profile_data=profile.profile_json,
        )
        plan: InterviewPlan | None = None
        error_code: str | None = None
        attempts = 0
        for attempt_number in range(1, 3):
            attempts = attempt_number
            try:
                raw = await self._provider.generate(planning_input)
                plan = InterviewPlan.model_validate(raw)
                validate_plan(plan, competencies)
                break
            except (ValidationError, ValueError) as error:
                error_code = type(error).__name__
        run = await self._plans.add(
            application_id=application.id,
            rubric_version_id=rubric.id,
            profile_id=profile.id,
            status=InterviewPlanStatus.READY if plan else InterviewPlanStatus.MANUAL_REVIEW,
            attempts=attempts,
            provider=self._provider.name,
            model=self._provider.model,
            language=profile.language,
            duration_seconds=duration_seconds,
            plan_json=plan.model_dump(mode="json") if plan else None,
            error_code=error_code if plan is None else None,
        )
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action=f"interview_plan.{run.status.value}",
            target_type="interview_plan_run",
            target_id=run.id,
        )
        return run

    async def get(self, run_id: UUID) -> InterviewPlanRun:
        self._actor.require_role(MembershipRole.OWNER, MembershipRole.RECRUITER)
        run = await self._plans.get(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Interview plan not found")
        return run

    async def approve(
        self, run_id: UUID, reviewed_plan: dict[str, object] | None
    ) -> InterviewPlanRun:
        self._actor.require_role(MembershipRole.OWNER, MembershipRole.RECRUITER)
        run = await self._plans.get_for_update(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Interview plan not found")
        if run.status is InterviewPlanStatus.APPROVED:
            return run
        raw_plan = reviewed_plan if reviewed_plan is not None else run.plan_json
        if raw_plan is None:
            raise HTTPException(status_code=409, detail="A valid reviewed plan is required")
        rubric = await self._rubrics.get_with_competencies(run.rubric_version_id)
        if rubric is None:
            raise HTTPException(status_code=409, detail="Interview plan rubric is unavailable")
        competencies = [
            {
                "id": item.id,
                "name": item.name,
                "question": item.question,
                "expected_evidence": item.expected_evidence,
            }
            for item in rubric.competencies
        ]
        try:
            plan = InterviewPlan.model_validate(raw_plan)
            validate_plan(plan, competencies)
        except (ValidationError, ValueError) as error:
            raise HTTPException(status_code=422, detail="Reviewed plan is invalid") from error
        if plan.language != run.language or plan.duration_seconds != run.duration_seconds:
            raise HTTPException(status_code=422, detail="Reviewed plan context cannot change")
        run.plan_json = plan.model_dump(mode="json")
        run.approved_snapshot = {
            "application_id": str(run.application_id),
            "rubric_version_id": str(run.rubric_version_id),
            "profile_id": str(run.profile_id),
            "schema_version": run.schema_version,
            "prompt_version": run.prompt_version,
            "provider": run.provider,
            "model": run.model,
            "language": run.language,
            "duration_seconds": run.duration_seconds,
            "plan": run.plan_json,
        }
        run.status = InterviewPlanStatus.APPROVED
        run.approved_at = datetime.now(UTC)
        run.approved_by_user_id = self._actor.user_id
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action="interview_plan.approved",
            target_type="interview_plan_run",
            target_id=run.id,
        )
        return run
